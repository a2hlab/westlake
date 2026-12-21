#!/usr/bin/env python3
# host-suite: darwin-safe
"""Behavioral host test and mutation suite for PR-M2: GmsProviderRuntime per-authority D2 lease dedup."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

RUNTIME = "src/framework/app-bridge/contentprovider/java/GmsProviderRuntime.java"
CLIENT = "src/framework/app-bridge/contentprovider/java/D2ProviderClient.java"
TRANSPORT = "src/framework/app-bridge/activity/java/D2HandleTransport.java"
ROUTER = "src/framework/app-bridge/activity/java/D2ServiceRouter.java"
IDENTITY = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
REAL_FILES = [RUNTIME, CLIENT, TRANSPORT, ROUTER, IDENTITY]

MUTANTS = [
    (
        "M2_no_reuse",
        RUNTIME,
        "                existing=(retiring==null&&!pendingForAuthority)?byAuthority.get(authority):null;\n"
        "                if(existing!=null&&(existing.retiring||existing.leaseClosed))existing=null;",
        "                existing=null;",
        "Provider cold-open contention",
    ),
    (
        "M2_reuse_wrong_identity",
        RUNTIME,
        "                if(!expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                    try{\n"
        "                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);\n"
        "                    }catch(IllegalStateException unverified){\n"
        "                        if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;\n"
        "                        return null;\n"
        "                    }\n"
        "                    int retireRes=retireConnectionIfOnAndSeq(existing, existingSeq, authority, resolved, expectedIdentity);\n"
        "                    if(retireRes<0)return null;\n"
        "                    if(retireRes==0){\n"
        "                        if(existing==lastRetryConn){\n"
        "                            if(++sameConnRetries>8)throw new IllegalStateException(\"Provider reuse contention\");\n"
        "                        }else{\n"
        "                            lastRetryConn=existing;\n"
        "                            sameConnRetries=1;\n"
        "                        }\n"
        "                    }\n"
        "                    continue;\n"
        "                }else{",
        "                if(false){\n"
        "                    retireConnectionIfOnAndSeq(existing, existingSeq, authority, resolved, expectedIdentity);\n"
        "                    continue;\n"
        "                }else{",
        "Provider reuse contention",
    ),
    (
        "M2_stale_precheck_kills_newer_incumbent",
        RUNTIME,
        "            resolved.requireEnabledCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);\n"
        "            throw denied;",
        "            resolved.requireEnabledCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            Connection c; synchronized(connections){c=byAuthority.get(authority);} if(c!=null)died(c.token);\n"
        "            throw denied;",
        "13c stale caller did NOT kill newer gen4 incumbent",
    ),
    (
        "M2_stale_disabled_evicts_reenabled",
        RUNTIME,
        "                    GmsProviderDirectory.Resolved currentNow = resolveAuthorityRetrySnapshot(authority);\n"
        "                    if (currentNow == null || !currentNow.enabled) {\n"
        "                        shouldEvict = true;\n"
        "                    }",
        "                    shouldEvict = true;",
        "13g stale disabled snapshot did NOT evict re-enabled healthy lease",
    ),
    (
        "M2_stale_caller_kills_newer_incumbent",
        RUNTIME,
        "                if(!expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                    try{\n"
        "                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);\n"
        "                    }catch(IllegalStateException unverified){\n"
        "                        if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;\n"
        "                        return null;\n"
        "                    }\n"
        "                    int retireRes=retireConnectionIfOnAndSeq(existing, existingSeq, authority, resolved, expectedIdentity);",
        "                if(!expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                    int retireRes=retireConnectionIfOnAndSeq(existing, existingSeq, authority, resolved, expectedIdentity);",
        "13a next gen2 acquire reused wGen2 (zero duplicate same-gen connections)",
    ),
    (
        "M2_component_switch_evict_ignores_seq",
        RUNTIME,
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "                    if(false\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "15d7 A->B->A switch did NOT kill freshly reused A lease",
    ),
    (
        "M2_positive_ref_commits_lease_closed",
        RUNTIME,
        "                    if(connections.get(token)!=c||c.retiring||(checkHandle&&(c.leaseClosed||c.closeUncertain||c.activeHandleChecks>0)))\n"
        "                        throw new IllegalStateException(\"Provider connection retired during validation\");",
        "                    if(connections.get(token)!=c||c.retiring)\n"
        "                        throw new IllegalStateException(\"Provider connection retired during validation\");",
        "15d6 positive ref(+1,0) rejected when leaseClosed set by concurrent reuse failure",
    ),
    (
        "M2_ref_failure_leaves_closed_in_byAuthority",
        RUNTIME,
        "                    if(leaseCallActive&&connections.get(token)==c){\n"
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.leaseClosed=true;\n"
        "                        if(uncertain)c.closeUncertain=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "                    if(false){\n"
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.leaseClosed=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "15c failed ref() removed closed lease from byAuthority",
    ),
    (
        "M2_reuse_commits_during_active_ref",
        RUNTIME,
        "                                            if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                    &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                    &&(existing.activeHandleChecks>0||existing.refCommitWaiters>0)&&!hasPendingClose(authority)){\n"
        "                                                waitedForRef=true;\n"
        "                                                if(!holdingCommitGate){\n"
        "                                                    existing.handleCommitWaiters++;\n"
        "                                                    holdingCommitGate=true;\n"
        "                                                }\n"
        "                                                while(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&(existing.activeHandleChecks>0||existing.refCommitWaiters>0)&&!hasPendingClose(authority)){\n"
        "                                                    if(!adapter.core.GmsM403Flags.content()){contentDisabled=true;break;}\n"
        "                                                    try{connections.wait();}\n"
        "                                                    catch(InterruptedException ie){\n"
        "                                                        Thread.currentThread().interrupt();\n"
        "                                                        interrupted=true;\n"
        "                                                        break;\n"
        "                                                    }\n"
        "                                                }\n"
        "                                                stillReusable=byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&!hasPendingClose(authority);\n"
        "                                            }\n"
        "                                            if(!contentDisabled&&!interrupted&&!waitedForRef){\n"
        "                                                if(!adapter.core.GmsM403Flags.content()){\n"
        "                                                    contentDisabled=true;\n"
        "                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&existing.activeHandleChecks==0&&existing.refCommitWaiters==0\n"
        "                                                        &&!hasPendingClose(authority)\n"
        "                                                        &&expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                                                    if(!holdingCommitGate){\n"
        "                                                        existing.handleCommitWaiters++;\n"
        "                                                        holdingCommitGate=true;\n"
        "                                                    }\n"
        "                                                    existing.activeHandleChecks++;\n"
        "                                                    readyForFinalHandle=true;\n"
        "                                                }else{\n"
        "                                                    break;\n"
        "                                                }\n"
        "                                            }\n"
        "                                        }\n"
        "                                        if(readyForFinalHandle){",
        "                                            if(!contentDisabled&&!interrupted&&!waitedForRef){\n"
        "                                                if(!adapter.core.GmsM403Flags.content()){\n"
        "                                                    contentDisabled=true;\n"
        "                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&true\n"
        "                                                        &&!hasPendingClose(authority)\n"
        "                                                        &&expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                                                    if(stable)existing.stable++;else existing.unstable++;\n"
        "                                                    existing.reuseSeq++;\n"
        "                                                    return reused;\n"
        "                                                }else{\n"
        "                                                    break;\n"
        "                                                }\n"
        "                                            }\n"
        "                                        }\n"
        "                                        if(false){",
        "15c concurrent ref() prevented reuse from committing closed lease",
    ),
    (
        "M2_reuse_waits_ignores_ref_commit_waiters",
        RUNTIME,
        "                                            if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                    &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                    &&(existing.activeHandleChecks>0||existing.refCommitWaiters>0)&&!hasPendingClose(authority)){",
        "                                            if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                    &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                    &&existing.activeHandleChecks>0&&!hasPendingClose(authority)){",
        "15d25 reuse waited for parked refCommitWaiters before running pass-2",
    ),
    (
        "M2_reuse_commit_caps_healthy_concurrency",
        RUNTIME,
        "                                    for(int commitPass=0;;commitPass++){",
        "                                    for(int commitPass=0;commitPass<2;commitPass++){",
        "15d28 healthy reuse drained 19 consecutive activeHandleChecks waves with zero false ISE",
    ),
    (
        "M2_reuse_skips_recheck_after_wait",
        RUNTIME,
        "                                            if(!contentDisabled&&!interrupted&&!waitedForRef){",
        "                                            if(!contentDisabled&&!interrupted){",
        "15c2 collision during concurrent ref() wait rejected after recheck",
    ),
    (
        "M2_reuse_releases_gate_before_pass2",
        RUNTIME,
        "                                                stillReusable=byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&!hasPendingClose(authority);\n"
        "                                            }",
        "                                                stillReusable=byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&!hasPendingClose(authority);\n"
        "                                                if(holdingCommitGate){existing.handleCommitWaiters--;holdingCommitGate=false;connections.notifyAll();}\n"
        "                                            }",
        "15d18 healthy ref(+1,0) blocked at gate while reuse ran pass-2 BMS recheck",
    ),
    (
        "M2_off_acquire_eats_lease_closed_token",
        RUNTIME,
        "    private static boolean retryStuckCloseIfOn(Connection target) {\n"
        "        boolean doRetire = false;\n"
        "        boolean doRetryClose = false;\n"
        "        boolean removedClean = false;\n"
        "        synchronized(connections){\n"
        "            if(!adapter.core.GmsM403Flags.content())throw new SecurityException(\"Provider route disabled\");",
        "    private static boolean retryStuckCloseIfOn(Connection target) {\n"
        "        boolean doRetire = false;\n"
        "        boolean doRetryClose = false;\n"
        "        boolean removedClean = false;\n"
        "        synchronized(connections){\n"
        "            if(false)throw new SecurityException(\"Provider route disabled\");",
        "15d3 paused acquire did NOT retry close under OFF",
    ),
    (
        "M2_3b_error_close_drops_ownership_in_retiring",
        RUNTIME,
        "        } catch (RuntimeException | Error err) {\n"
        "            synchronized (connections) {\n"
        "                retire.closeUncertain = true;\n"
        "                retire.retryingClose = false;\n"
        "                connections.notifyAll();\n"
        "            }\n"
        "            throw err;\n"
        "        }",
        "        } catch (RuntimeException | Error err) {\n"
        "            synchronized (connections) {\n"
        "                retire.retryingClose = false;\n"
        "                if (err instanceof Error) connections.remove(retire.token, retire);\n"
        "                else retire.closeUncertain = true;\n"
        "                connections.notifyAll();\n"
        "            }\n"
        "            throw err;\n"
        "        }",
        "15d10 died() retried close and retained ownership on OOM",
    ),
    (
        "M2_acquire_eats_clean_lease_closed_token",
        RUNTIME,
        "    private static Connection findRetiring(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if ((c.retiring || c.closeUncertain) && authority.equals(c.authority)) return c;\n"
        "        }\n"
        "        return null;\n"
        "    }",
        "    private static Connection findRetiring(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if ((c.retiring || c.leaseClosed) && authority.equals(c.authority)) return c;\n"
        "        }\n"
        "        return null;\n"
        "    }",
        "Retiring provider close pending",
    ),
    (
        "M2_ref_failure_forgets_lease_closed",
        RUNTIME,
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.leaseClosed=true;\n"
        "                        if(uncertain)c.closeUncertain=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.leaseClosed=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "15d2 ref() close failure prevented duplicate live binding",
    ),
    (
        "M2_ref_off_blocks_release_conversion",
        RUNTIME,
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.leaseClosed=true;\n"
        "                        if(uncertain)c.closeUncertain=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "                        byAuthority.remove(c.authority,c);\n"
        "                        c.retiring=true;\n"
        "                    }\n"
        "                    if(checkHandle){c.activeHandleChecks--;}",
        "15d2 caller 1 release conversion STILL succeeds while closeUncertain",
    ),
    (
        "M2_ref_sum_int_overflow_skips_handle",
        RUNTIME,
        "        synchronized(connections){c=connections.get(token);if(c==null)return false;\n"
        "            if(netDelta>Integer.MAX_VALUE||netDelta<Integer.MIN_VALUE)throw new IllegalStateException(\"Provider reference overflow\");",
        "        synchronized(connections){c=connections.get(token);if(c==null)return false;",
        "Provider route disabled",
    ),
    (
        "M2_ref_unknown_token_overflow_before_lookup",
        RUNTIME,
        "        long netDelta=(long)stable+unstable;\n"
        "        boolean checkHandle=netDelta>0;\n"
        "        boolean closeSoleOffImmediate=false;\n"
        "        Connection c;\n"
        "        synchronized(connections){c=connections.get(token);if(c==null)return false;\n"
        "            if(netDelta>Integer.MAX_VALUE||netDelta<Integer.MIN_VALUE)throw new IllegalStateException(\"Provider reference overflow\");",
        "        long netDelta=(long)stable+unstable;\n"
        "        if(netDelta>Integer.MAX_VALUE||netDelta<Integer.MIN_VALUE)throw new IllegalStateException(\"Provider reference overflow\");\n"
        "        boolean checkHandle=netDelta>0;\n"
        "        boolean closeSoleOffImmediate=false;\n"
        "        Connection c;\n"
        "        synchronized(connections){c=connections.get(token);if(c==null)return false;",
        "15e2 unknown token with overflowing ref deltas returned false instead of throwing before lookup",
    ),
    (
        "M2_same_pkg_component_switch_reused",
        RUNTIME,
        "    private static String leaseOwnerKey(GmsProviderDirectory.Resolved r) {\n"
        "        return r.identity.leaseIdentity() + \"\\0\" + r.info.name + \"\\0\" + r.info.processName + \"\\0\" + r.info.exported;\n"
        "    }",
        "    private static String leaseOwnerKey(GmsProviderDirectory.Resolved r) {\n"
        "        return r.identity.leaseIdentity();\n"
        "    }",
        "15d4 same-package component switch during reuse rejected",
    ),
    (
        "M2_reuse_skips_authority_collision",
        RUNTIME,
        "                                        resolved.requireEnabledCurrent();\n"
        "                                        evictOnSec=false;\n"
        "                                        GmsProviderDirectory.Resolved currentOwner=resolveAuthorityRetrySnapshot(authority);\n"
        "                                        evictOnSec=true;\n"
        "                                        if(currentOwner==null||!currentOwner.enabled\n"
        "                                                ||!expectedIdentity.equals(leaseOwnerKey(currentOwner))){\n"
        "                                            throw new SecurityException(\"Provider authority owner changed\");\n"
        "                                        }\n"
        "                                        if(resolved.identity.uid!=session.identity.uid",
        "                                        resolved.requireEnabledCurrent();\n"
        "                                        if(resolved.identity.uid!=session.identity.uid",
        "13e cross-package authority collision during same-identity reuse rejected",
    ),
    (
        "M2_unrelated_catalogue_drift_evicts_lease",
        RUNTIME,
        "                        }catch(SecurityException revoked){\n"
        "                            if(evictOnSec)evictReuseOnExit=true;\n"
        "                            reuseSecErr=revoked;",
        "                        }catch(SecurityException revoked){\n"
        "                            evictReuseOnExit=true;\n"
        "                            reuseSecErr=revoked;",
        "13e collision rejected caller 2 without evicting caller 1's live lease",
    ),
    (
        "M2_r2_drift_no_retry_snapshot",
        RUNTIME,
        "    private static GmsProviderDirectory.Resolved resolveAuthorityRetrySnapshot(String authority) {\n"
        "        try {\n"
        "            return GmsProviderDirectory.resolve(authority);\n"
        "        } catch (SecurityException drift) {\n"
        "            if (!isUnrelatedCatalogueDrift(drift)) throw drift;\n"
        "            return GmsProviderDirectory.resolve(authority);\n"
        "        }\n"
        "    }",
        "    private static GmsProviderDirectory.Resolved resolveAuthorityRetrySnapshot(String authority) {\n"
        "        return GmsProviderDirectory.resolve(authority);\n"
        "    }",
        "Catalogue membership changed",
    ),
    (
        "M2_reuse_refcount_overflow",
        RUNTIME,
        "                                                    if((stable&&existing.stable==Integer.MAX_VALUE)\n"
        "                                                            ||(!stable&&existing.unstable==Integer.MAX_VALUE)\n"
        "                                                            ||nextTotal>Integer.MAX_VALUE){\n"
        "                                                        refOverflow=true;",
        "                                                    if(false){\n"
        "                                                        refOverflow=true;",
        "15e reuse overflow rejected without killing live lease",
    ),
    (
        "M2_cold_io_close_fail_swallowed",
        RUNTIME,
        "                        if(uncertain){\n"
        "                            Error closeError=(recordedCloseErr instanceof Error)\n"
        "                                    ?(Error)recordedCloseErr\n"
        "                                    :firstSuppressedError(failure);\n"
        "                            if(closeError!=null){\n"
        "                                if(closeError!=failure){\n"
        "                                    try{closeError.addSuppressed(failure);}catch(Throwable ignored){}\n"
        "                                }\n"
        "                                throw closeError;\n"
        "                            }\n"
        "                            RuntimeException rt=(recordedCloseErr instanceof RuntimeException)\n"
        "                                    ?(RuntimeException)recordedCloseErr\n"
        "                                    :firstSuppressedRuntime(failure);\n"
        "                            if(rt!=null){\n"
        "                                if(rt!=failure){\n"
        "                                    try{rt.addSuppressed(failure);}catch(Throwable ignored){}\n"
        "                                }\n"
        "                                throw rt;\n"
        "                            }\n"
        "                            if(failure instanceof Error)throw (Error)failure;\n"
        "                            throw new IllegalStateException(\"Provider lease close failed\",failure);\n"
        "                        }",
        "                        if(false){}",
        "15f cold-start IOException + close failure propagated RuntimeException instead of null",
    ),
    (
        "M2_cold_non_io_error_swallows_close_error",
        RUNTIME,
        "                            Error closeError=(recordedCloseErr instanceof Error)\n"
        "                                    ?(Error)recordedCloseErr\n"
        "                                    :firstSuppressedError(failure);\n"
        "                            if(closeError!=null){\n"
        "                                if(closeError!=failure){\n"
        "                                    try{closeError.addSuppressed(failure);}catch(Throwable ignored){}\n"
        "                                }\n"
        "                                throw closeError;\n"
        "                            }",
        "                            if(false){}",
        "15f2 cold-start SecurityException + Error close failure propagated Error directly",
    ),
    (
        "M2_cold_handle_fail_double_closes",
        RUNTIME,
        "                    if(handleFailed){\n"
        "                        // Lease.handle() already invoked close() on failure; do NOT double-close.",
        "                    if(false){\n"
        "                        // Lease.handle() already invoked close() on failure; do NOT double-close.",
        "15f2 cold-start handle() failure did NOT double-close",
    ),
    (
        "M2_drain_pending_error_keeps_closing_stuck",
        RUNTIME,
        "                }catch(RuntimeException | Error stillUnknown){\n"
        "                    releasePendingCloseClaim(target);\n"
        "                    if(stillUnknown instanceof Error)throw (Error)stillUnknown;\n"
        "                    if(claimedMatches.get(idx))failedForAuthority=true;\n"
        "                }",
        "                }catch(RuntimeException | Error stillUnknown){\n"
        "                    if(stillUnknown instanceof Error)throw (Error)stillUnknown;\n"
        "                    releasePendingCloseClaim(target);\n"
        "                    if(claimedMatches.get(idx))failedForAuthority=true;\n"
        "                }",
        "15f2 second drainPendingCloses also retried Error close (closing flag was NOT left stuck)",
    ),
    (
        "M2_remove_races_inflight_handle_oom",
        RUNTIME,
        "                while(connections.get(token)==c&&(c.activeHandleChecks>0||(c.retiring&&c.retryingClose&&!c.closeUncertain))){\n"
        "                    try{connections.wait();}\n"
        "                    catch(InterruptedException ie){interrupted=true;}\n"
        "                }\n"
        "                if(interrupted)Thread.currentThread().interrupt();",
        "                if(false){}",
        "15d15 T2 waiting on activeHandleChecks==0",
    ),
    (
        "M2_remove_interrupt_leaks_retiring_slot",
        RUNTIME,
        "                while(connections.get(token)==c&&(c.activeHandleChecks>0||(c.retiring&&c.retryingClose&&!c.closeUncertain))){\n"
        "                    try{connections.wait();}\n"
        "                    catch(InterruptedException ie){interrupted=true;}\n"
        "                }\n"
        "                if(interrupted)Thread.currentThread().interrupt();",
        "                while(connections.get(token)==c&&(c.activeHandleChecks>0||(c.retiring&&c.retryingClose&&!c.closeUncertain))){\n"
        "                    try{connections.wait();}\n"
        "                    catch(InterruptedException ie){Thread.currentThread().interrupt();throw new IllegalStateException(\"Provider cleanup interrupted\",ie);}\n"
        "                }",
        "15d19 interrupted remove() completed cleanup uninterruptibly and preserved interrupt flag",
    ),
    (
        "M2_ref_release_fails_during_crossgen_retire",
        RUNTIME,
        "                    while(connections.get(token)==c&&c.crossGenRetiring&&c.retryingClose&&!c.closeUncertain&&isContentEnabled()){\n"
        "                        try{connections.wait();}\n"
        "                        catch(InterruptedException ie){waitRetireInterrupted=true;}\n"
        "                    }",
        "                    if(false){}",
        "15d34a ref(-1,+1) waited for cross-gen normal close and returned false instead of throwing Provider cleanup pending",
    ),
    (
        "M2_r11_off_release_waits_for_died_close",
        RUNTIME,
        "                    while(connections.get(token)==c&&c.crossGenRetiring&&c.retryingClose&&!c.closeUncertain&&isContentEnabled()){",
        "                    while(connections.get(token)==c&&c.retiring&&c.retryingClose&&!c.closeUncertain){",
        "15d34d OFF ref(-1,+1) during paused died() close immediately threw Provider cleanup pending without waiting",
    ),
    (
        "M2_died_recoverable_fail_skips_close_uncertain",
        RUNTIME,
        "            if(claimed){\n"
        "                synchronized(connections){\n"
        "                    retire.closeUncertain=true;\n"
        "                    retire.retryingClose=false;\n"
        "                    connections.notifyAll();\n"
        "                }\n"
        "            }",
        "            if(claimed){\n"
        "                synchronized(connections){\n"
        "                    retire.retryingClose=false;\n"
        "                    connections.notifyAll();\n"
        "                }\n"
        "            }",
        "15d34c died() recoverable close failure set closeUncertain so ref(-1,+1)/remove() during T1 immediately returned Provider cleanup pending",
    ),
    (
        "M2_remove_fails_during_crossgen_retire",
        RUNTIME,
        "                while(connections.get(token)==c&&(c.activeHandleChecks>0||(c.retiring&&c.retryingClose&&!c.closeUncertain))){",
        "                while(connections.get(token)==c&&c.activeHandleChecks>0){",
        "15d34b remove(oldToken,true) waited for cross-gen normal close and returned true instead of throwing Provider cleanup pending",
    ),
    (
        "M2_reuse_commits_eof_closed_channel",
        RUNTIME,
        "                                                try{\n"
        "                                                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                                                    finalHandleEntered=true;\n"
        "                                                    existing.lease.handle();\n"
        "                                                    finalHandleOk=true;",
        "                                                try{\n"
        "                                                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                                                    finalHandleEntered=true;\n"
        "                                                    if(false)existing.lease.handle();\n"
        "                                                    finalHandleOk=true;",
        "15c4 D2 EOF channel close during off-lock BMS recheck prevented committing dead binder",
    ),
    (
        "M2_crossgen_retire_busy_spins_on_active_ref",
        RUNTIME,
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeReuses>0||target.refCommitWaiters>0){",
        "15d20 cross-gen retire waited for in-flight ref(+1,0) instead of throwing reuse contention",
    ),
    (
        "M2_retire_ignores_active_reuse",
        RUNTIME,
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){\n"
        "                        target.handleCommitWaiters++;\n"
        "                        holdingGate=true;\n"
        "                        waited=true;\n"
        "                        while(connections.get(target.token)==target&&byAuthority.get(target.authority)==target\n"
        "                                &&!target.retiring&&!target.leaseClosed&&!target.retryingClose\n"
        "                                &&(target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0)){",
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.refCommitWaiters>0){\n"
        "                        target.handleCommitWaiters++;\n"
        "                        holdingGate=true;\n"
        "                        waited=true;\n"
        "                        while(connections.get(target.token)==target&&byAuthority.get(target.authority)==target\n"
        "                                &&!target.retiring&&!target.leaseClosed&&!target.retryingClose\n"
        "                                &&(target.activeHandleChecks>0||target.refCommitWaiters>0)){",
        "15d7c stale B waited on activeReuses barrier and did NOT kill concurrently reusing A lease",
    ),
    (
        "M2_crossgen_retire_seq_drift_false_ise",
        RUNTIME,
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "                    if(target.reuseSeq!=expectedSeq)return 0;\n"
        "                    if(target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "15d30 cross-gen retire drained 10 concurrent old-gen reuses without false Provider reuse contention",
    ),
    (
        "M2_ref_commit_misses_reuse_seq",
        RUNTIME,
        "                    c.stable=(int)nextStable;c.unstable=(int)nextUnstable;if(checkHandle)c.reuseSeq++;return true;",
        "                    c.stable=(int)nextStable;c.unstable=(int)nextUnstable;return true;",
        "15d31 stale B after completed A->B->A positive ref(+1,0) did NOT kill healthy A lease",
    ),
    (
        "M2_t1_winner_false_ise_on_successor_close",
        RUNTIME,
        "                synchronized(connections){\n"
        "                    if(connections.get(retiring.token)==retiring&&(retiring.retiring||retiring.closeUncertain))\n"
        "                        throw new IllegalStateException(\"Retiring provider close pending\");\n"
        "                }",
        "                synchronized(connections){\n"
        "                    if(findRetiring(authority)!=null)throw new IllegalStateException(\"Retiring provider close pending\");\n"
        "                }",
        "15d32 T1 winner waited for successor normal close instead of throwing false Retiring provider close pending",
    ),
    (
        "M2_reuse_turnover_false_ise",
        RUNTIME,
        "                    if(refOverflow)throw new IllegalStateException(\"Provider reference overflow\");\n"
        "                    if(existing==lastRetryConn){\n"
        "                        if(++sameConnRetries>8)throw new IllegalStateException(\"Provider reuse contention\");\n"
        "                    }else{\n"
        "                        lastRetryConn=existing;\n"
        "                        sameConnRetries=1;\n"
        "                    }",
        "                    if(refOverflow)throw new IllegalStateException(\"Provider reference overflow\");\n"
        "                    if(++sameConnRetries>8)throw new IllegalStateException(\"Provider reuse contention\");",
        "15d33 healthy reuse survived 12 consecutive normal remove()+reopen turnovers without false Provider reuse contention",
    ),
    (
        "M2_crossgen_retire_skips_recheck_after_wait",
        RUNTIME,
        "            if(waited){\n"
        "                try{\n"
        "                    requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);\n"
        "                }catch(IllegalStateException unverified){\n"
        "                    if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;\n"
        "                    return -1;\n"
        "                }",
        "            if(waited){\n"
        "                /* mutated: skip post-wait recheck */",
        "15d7 A->B->A switch did NOT kill freshly reused A lease",
    ),
    (
        "M2_ref_postwait_commits_eof_channel",
        RUNTIME,
        "                    postWaitEntered=true;\n"
        "                    try{c.lease.handle();}catch(IOException error){throw new IllegalStateException(\"Provider connection died\",error);}\n"
        "                    postWaitEntered=false;",
        "                    postWaitEntered=true;\n"
        "                    if(false)try{c.lease.handle();}catch(IOException error){throw new IllegalStateException(\"Provider connection died\",error);}\n"
        "                    postWaitEntered=false;",
        "15c7 positive ref(+1,0) rejected EOF-closed channel after post-wait re-probe",
    ),
    (
        "M2_ref_postwait_runs_extra_bms_ipc",
        RUNTIME,
        "                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                    postWaitReusingArmed=true;\n"
        "                    postWaitEntered=true;",
        "                    if(false)REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                    postWaitReusingArmed=true;\n"
        "                    postWaitEntered=true;",
        "15c8b positive ref(+1,0) post-wait c.lease.handle() skipped extra BMS IPC",
    ),
    (
        "M2_ref_postwait_skips_recheck_current",
        RUNTIME,
        "            try{\n"
        "                if(!isContentEnabled()){\n"
        "                    SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                    closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                    throw offErr;\n"
        "                }\n"
        "                if(c.recheckCurrent!=null){\n"
        "                    try{\n"
        "                        c.recheckCurrent.run();",
        "            try{\n"
        "                if(!isContentEnabled()){\n"
        "                    SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                    closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                    throw offErr;\n"
        "                }\n"
        "                if(false&&c.recheckCurrent!=null){\n"
        "                    try{\n"
        "                        c.recheckCurrent.run();",
        "15c8 positive ref(+1,0) rejected transient BMS ISE via recheckCurrent without closing healthy lease",
    ),
    (
        "M2_ref_postwait_revoked_skips_close",
        RUNTIME,
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        closeRefLeaseAndMark(token,c,revoked);\n"
        "                        throw revoked;",
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        throw revoked;",
        "15c8d post-wait SecurityException revocation closed and evicted revoked binding",
    ),
    (
        "M2_ref_nowait_transient_bms_kills_lease",
        RUNTIME,
        "                    }catch(Throwable transientOrOff){\n"
        "                        if(!isContentEnabled()\n"
        "                                ||(transientOrOff instanceof IllegalStateException\n"
        "                                    &&\"M4-03 disabled\".equals(transientOrOff.getMessage()))){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.\n"
        "                        if(c.isAliveProbe!=null){\n"
        "                            boolean stillAlive=true;\n"
        "                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}\n"
        "                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);\n"
        "                        }\n"
        "                        throw transientOrOff;",
        "                    }catch(Throwable transientOrOff){\n"
        "                        if(!isContentEnabled()\n"
        "                                ||(transientOrOff instanceof IllegalStateException\n"
        "                                    &&\"M4-03 disabled\".equals(transientOrOff.getMessage()))){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        closeRefLeaseAndMark(token,c,transientOrOff);\n"
        "                        throw transientOrOff;",
        "15c8c no-wait transient BMS error rejected ref without closing healthy lease",
    ),
    (
        "M2_r7_a1_recheck_skips_mid_off_check",
        RUNTIME,
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        if(!isContentEnabled())throw new RefState.RouteDisabledException();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                    };",
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                    };",
        "15d3g single-holder OFF after session.requireCurrent() rejected BEFORE target BMS and closed sole binding (A1)",
    ),
    (
        "M2_r7_a2_transient_bms_after_eof_skips_evict",
        RUNTIME,
        "                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.\n"
        "                        if(c.isAliveProbe!=null){\n"
        "                            boolean stillAlive=true;\n"
        "                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}\n"
        "                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);\n"
        "                        }\n"
        "                        throw transientOrOff;\n"
        "                    }\n"
        "                    if(!isContentEnabled()){",
        "                        // R7 + R8 mutated: skip liveness probe on transient BMS error.\n"
        "                        throw transientOrOff;\n"
        "                    }\n"
        "                    if(!isContentEnabled()){",
        "15c7c no-wait EOF + transient BMS ISE closed and immediately evicted from byAuthority (A2)",
    ),
    (
        "M2_r7_a3_off_ref_ignores_t1_retrying_close",
        RUNTIME,
        "                    if(connections.get(token)!=c)return false;\n"
        "                    if(c.retiring||c.retryingClose)throw new IllegalStateException(\"Provider cleanup pending\");",
        "                    if(connections.get(token)!=c)return false;\n"
        "                    if(c.retiring)throw new IllegalStateException(\"Provider cleanup pending\");",
        "15d34e OFF ref(-1,+1) during in-flight T1 retry close immediately threw Provider cleanup pending (A3)",
    ),
    (
        "M2_r7_nowait_recheck_inside_handle_misses_eof",
        RUNTIME,
        "            if(checkHandle){\n"
        "                if(c.recheckCurrent!=null){\n"
        "                    if(!isContentEnabled()){\n"
        "                        SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                        closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                        throw offErr;\n"
        "                    }\n"
        "                    try{\n"
        "                        c.recheckCurrent.run();\n"
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        closeRefLeaseAndMark(token,c,revoked);\n"
        "                        throw revoked;\n"
        "                    }catch(Throwable transientOrOff){\n"
        "                        if(!isContentEnabled()\n"
        "                                ||(transientOrOff instanceof IllegalStateException\n"
        "                                    &&\"M4-03 disabled\".equals(transientOrOff.getMessage()))){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.\n"
        "                        if(c.isAliveProbe!=null){\n"
        "                            boolean stillAlive=true;\n"
        "                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}\n"
        "                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);\n"
        "                        }\n"
        "                        throw transientOrOff;\n"
        "                    }\n"
        "                    if(!isContentEnabled()){\n"
        "                        SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                        closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                        throw offErr;\n"
        "                    }\n"
        "                }\n"
        "                refState=new RefState();\n"
        "                REF_STATE.set(refState);\n"
        "                refStateArmed=true;\n"
        "                if(c.recheckCurrent!=null){\n"
        "                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                    reusingArmed=true;\n"
        "                }\n"
        "            }",
        "            if(checkHandle){\n"
        "                refState=new RefState();\n"
        "                REF_STATE.set(refState);\n"
        "                refStateArmed=true;\n"
        "            }",
        "15c7b",
    ),
    (
        "M2_r4_ref_rejects_authority_collision",
        RUNTIME,
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        if(!isContentEnabled())throw new RefState.RouteDisabledException();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                    };",
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        if(!isContentEnabled())throw new RefState.RouteDisabledException();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                        try{GmsProviderDirectory.resolve(authority);}catch(SecurityException se){if(\"Provider authority collision\".equals(se.getMessage()))throw se;}\n"
        "                    };",
        "16b-4 R4 authority collision did NOT reject positive ref(+1,0) (Decision 2b)",
    ),
    (
        "M2_r5_ref_checks_cross_uid_trust",
        RUNTIME,
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        if(!isContentEnabled())throw new RefState.RouteDisabledException();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                    };",
        "                    Runnable recheckCurrent=()->{\n"
        "                        session.requireCurrent();\n"
        "                        if(!isContentEnabled())throw new RefState.RouteDisabledException();\n"
        "                        resolved.requireEnabledCurrent();\n"
        "                        if(resolved.identity.uid!=session.identity.uid&&!adapter.packagemanager.GmsPackageTrust.provider(session.identity,resolved.identity,resolved.info.exported))throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");\n"
        "                    };",
        "16b-4 R5 cross-UID trust revocation did NOT reject positive ref(+1,0) (Decision 2b)",
    ),
    (
        "M2_c7_error_close_probes_isalive",
        RUNTIME,
        "            } catch (RuntimeException | Error err) {\n"
        "                lastCloseError = err;\n"
        "                closeFlags.set(CLOSE_FLAG_FAILED);\n"
        "                throw err;\n"
        "            }",
        "            } catch (RuntimeException | Error err) {\n"
        "                lastCloseError = err;\n"
        "                closeFlags.set(CLOSE_FLAG_FAILED);\n"
        "                try { raw.isAlive(); } catch (Throwable ignored) {}\n"
        "                throw err;\n"
        "            }",
        "15d11 C3 remove() propagated StackOverflowError with zero extra isAlive() probe (C7)",
    ),
    (
        "M2_r8_isalive_probe_error_kills_shared_binding",
        RUNTIME,
        "        @Override public boolean isAlive() {\n"
        "            RefState refState = REF_STATE.get();\n"
        "            if (refState != null) {\n"
        "                try {\n"
        "                    return raw.isAlive();\n"
        "                } catch (RuntimeException | Error probeErr) {\n"
        "                    // R8: transient isAlive() probe error rejects ref without closing healthy shared binding.\n"
        "                    refState.deferredErr = probeErr;\n"
        "                    return true;\n"
        "                }\n"
        "            }\n"
        "            return raw.isAlive();\n"
        "        }",
        "        @Override public boolean isAlive() { return raw.isAlive(); }",
        "15c8c no-wait isAlive() probe OOM propagated without closing shared binding",
    ),
    (
        "M2_multi_holder_off_ref_closes_binding",
        RUNTIME,
        "                if(!isContentEnabled()){\n"
        "                    boolean soleHolder=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==0;\n"
        "                    if(!soleHolder)throw new SecurityException(\"Provider route disabled\");\n"
        "                    // Decision 1a (R10): single holder OFF closes sole binding identically to main.\n"
        "                    markRefClosingLocked(c);\n"
        "                    closeSoleOffImmediate=true;\n"
        "                }",
        "                if(!isContentEnabled()){\n"
        "                    markRefClosingLocked(c);\n"
        "                    closeSoleOffImmediate=true;\n"
        "                }",
        "15d3c-1 multi-holder direct OFF ref(+1,0) preserved shared binding",
    ),
    (
        "M2_single_holder_off_ref_preserves_binding",
        RUNTIME,
        "                if(!isContentEnabled()){\n"
        "                    boolean soleHolder=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==0;\n"
        "                    if(!soleHolder)throw new SecurityException(\"Provider route disabled\");\n"
        "                    // Decision 1a (R10): single holder OFF closes sole binding identically to main.\n"
        "                    markRefClosingLocked(c);\n"
        "                    closeSoleOffImmediate=true;\n"
        "                }",
        "                if(!isContentEnabled()){\n"
        "                    throw new SecurityException(\"Provider route disabled\");\n"
        "                }",
        "15b single-holder OFF ref(+1,0) closed sole binding matching main",
    ),
    (
        "M2_sole_off_close_allows_concurrent_reopen",
        RUNTIME,
        "    private static void markRefClosingLocked(Connection c) {\n"
        "        byAuthority.remove(c.authority, c);\n"
        "        c.leaseClosed = true;\n"
        "    }",
        "    private static void markRefClosingLocked(Connection c) {\n"
        "        byAuthority.remove(c.authority, c);\n"
        "    }",
        "15d3e concurrent OFF->ON acquire waited during single-holder OFF close and opened zero duplicate binding",
    ),
    (
        "M2_ref_off_waits_for_gate_then_commits",
        RUNTIME,
        "                while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed\n"
        "                        &&!c.closeUncertain&&!c.retryingClose&&c.handleCommitWaiters>0){\n"
        "                    if(!isContentEnabled())throw new SecurityException(\"Provider route disabled\");",
        "                while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed\n"
        "                        &&!c.closeUncertain&&!c.retryingClose&&c.handleCommitWaiters>0){",
        "15d3f OFF-entered ref(+1,0) while handleCommitWaiters>0 rejected immediately instead of waiting for OFF->ON",
    ),
    (
        "M2_ref_nowait_revoked_skips_close",
        RUNTIME,
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        closeRefLeaseAndMark(token,c,revoked);\n"
        "                        throw revoked;",
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        throw revoked;",
        "15c8d-nw-r3 no-wait session revocation closed binding",
    ),
    (
        "M2_mid_handle_off_closes_shared_binding",
        RUNTIME,
        "                    if(!isContentEnabled()){\n"
        "                        SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                        closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                        throw offErr;\n"
        "                    }\n"
        "                }",
        "                    if(!isContentEnabled()){\n"
        "                        SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                        closeRefLeaseAndMark(token,c,offErr);\n"
        "                        throw offErr;\n"
        "                    }\n"
        "                }",
        "15d3c-2 mid-handle ON->OFF on multi-holder preserved shared binding",
    ),
    (
        "M2_mid_handle_sole_off_preserves_binding",
        RUNTIME,
        "                    if(!isContentEnabled()){\n"
        "                        SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                        closeIfSoleHolderOff(token,c,0,offErr);\n"
        "                        throw offErr;\n"
        "                    }\n"
        "                }",
        "                    if(!isContentEnabled()){\n"
        "                        throw new SecurityException(\"Provider route disabled\");\n"
        "                    }\n"
        "                }",
        "15d3d-2 mid-handle ON->OFF on single-holder closed sole binding matching main",
    ),
    (
        "M2_post_handle_sole_off_preserves_binding",
        RUNTIME,
        "                    if(!isContentEnabled()){\n"
        "                        boolean soleNow=(c.stable+c.unstable==1)&&c.activeReuses==0&&c.activeHandleChecks==0&&c.refCommitWaiters==0;\n"
        "                        if(!soleNow)throw new SecurityException(\"Provider route disabled\");\n"
        "                        markRefClosingLocked(c);\n"
        "                        c.activeHandleChecks++;\n"
        "                        closeSoleOffOnCommit=true;\n"
        "                    }",
        "                    if(!isContentEnabled()){\n"
        "                        throw new SecurityException(\"Provider route disabled\");\n"
        "                    }",
        "15d3d-3 pre-commit Lock#2 ON->OFF on single-holder closed sole binding matching main",
    ),
    (
        "M2_ref_postwait_allows_off_commit",
        RUNTIME,
        "            try{\n"
        "                if(!isContentEnabled()){\n"
        "                    SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                    closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                    throw offErr;\n"
        "                }\n"
        "                if(c.recheckCurrent!=null){\n"
        "                    try{\n"
        "                        c.recheckCurrent.run();\n"
        "                    }catch(SecurityException revoked){\n"
        "                        if(revoked instanceof RefState.RouteDisabledException||!isContentEnabled()){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        closeRefLeaseAndMark(token,c,revoked);\n"
        "                        throw revoked;\n"
        "                    }catch(Throwable transientOrOff){\n"
        "                        if(!isContentEnabled()\n"
        "                                ||(transientOrOff instanceof IllegalStateException\n"
        "                                    &&\"M4-03 disabled\".equals(transientOrOff.getMessage()))){\n"
        "                            SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                            closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                            throw offErr;\n"
        "                        }\n"
        "                        // R7 + R8: transient BMS error preserves only a healthy binding; EOF during recheck closes & evicts.\n"
        "                        if(c.isAliveProbe!=null){\n"
        "                            boolean stillAlive=true;\n"
        "                            try{stillAlive=c.isAliveProbe.getAsBoolean();}catch(RuntimeException | Error probeErr){stillAlive=true;}\n"
        "                            if(!stillAlive)closeRefLeaseAndMark(token,c,transientOrOff);\n"
        "                        }\n"
        "                        throw transientOrOff;\n"
        "                    }\n"
        "                }\n"
        "                if(!isContentEnabled()){\n"
        "                    SecurityException offErr=new SecurityException(\"Provider route disabled\");\n"
        "                    closeIfSoleHolderOff(token,c,1,offErr);\n"
        "                    throw offErr;\n"
        "                }\n"
        "                RefState postWaitRefState=null;\n"
        "                boolean postWaitRefArmed=false;\n"
        "                boolean postWaitReusingArmed=false;\n"
        "                try{\n"
        "                    postWaitRefState=new RefState();\n"
        "                    REF_STATE.set(postWaitRefState);\n"
        "                    postWaitRefArmed=true;\n"
        "                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                    postWaitReusingArmed=true;\n"
        "                    postWaitEntered=true;\n"
        "                    try{c.lease.handle();}catch(IOException error){throw new IllegalStateException(\"Provider connection died\",error);}\n"
        "                    postWaitEntered=false;\n"
        "                    if(postWaitRefState.deferredErr!=null){\n"
        "                        if(postWaitRefState.deferredErr instanceof Error)throw (Error)postWaitRefState.deferredErr;\n"
        "                        if(postWaitRefState.deferredErr instanceof RuntimeException)throw (RuntimeException)postWaitRefState.deferredErr;\n"
        "                        throw new IllegalStateException(\"Provider validation failed\",postWaitRefState.deferredErr);\n"
        "                    }\n"
        "                    postWaitOk=true;\n"
        "                }finally{\n"
        "                    if(postWaitReusingArmed)REUSING_HANDLE.remove();\n"
        "                    if(postWaitRefArmed)REF_STATE.remove();\n"
        "                }\n"
        "            }catch(Throwable err){\n"
        "                postWaitErr=err;\n"
        "                throw err;\n"
        "            }finally{\n"
        "                if(!postWaitOk){\n"
        "                    boolean uncertain=postWaitEntered&&isHandleCloseUncertain(c.closeFlags,postWaitErr);\n"
        "                    synchronized(connections){\n"
        "                        if(postWaitEntered&&connections.get(token)==c){\n"
        "                            byAuthority.remove(c.authority,c);\n"
        "                            c.leaseClosed=true;\n"
        "                            if(uncertain)c.closeUncertain=true;\n"
        "                        }\n"
        "                        c.activeHandleChecks--;\n"
        "                        connections.notifyAll();\n"
        "                    }\n"
        "                }\n"
        "            }\n"
        "            boolean closeSoleOffPostWait=false;\n"
        "            synchronized(connections){\n"
        "                c.activeHandleChecks--;\n"
        "                connections.notifyAll();\n"
        "                if(connections.get(token)!=c||c.retiring||c.leaseClosed||c.closeUncertain||c.activeHandleChecks>0)\n"
        "                    throw new IllegalStateException(\"Provider connection retired during validation\");\n"
        "                if(!isContentEnabled()){",
        "            try{\n"
        "                if(c.recheckCurrent!=null){\n"
        "                    try{\n"
        "                        c.recheckCurrent.run();\n"
        "                    }catch(SecurityException revoked){\n"
        "                        if(!(revoked instanceof RefState.RouteDisabledException)){\n"
        "                            closeRefLeaseAndMark(token,c,revoked);\n"
        "                            throw revoked;\n"
        "                        }\n"
        "                    }\n"
        "                }\n"
        "                RefState postWaitRefState=null;\n"
        "                boolean postWaitRefArmed=false;\n"
        "                boolean postWaitReusingArmed=false;\n"
        "                try{\n"
        "                    postWaitRefState=new RefState();\n"
        "                    REF_STATE.set(postWaitRefState);\n"
        "                    postWaitRefArmed=true;\n"
        "                    REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                    postWaitReusingArmed=true;\n"
        "                    postWaitEntered=true;\n"
        "                    try{c.lease.handle();}catch(IOException error){throw new IllegalStateException(\"Provider connection died\",error);}\n"
        "                    postWaitEntered=false;\n"
        "                    if(postWaitRefState.deferredErr!=null){\n"
        "                        if(postWaitRefState.deferredErr instanceof Error)throw (Error)postWaitRefState.deferredErr;\n"
        "                        if(postWaitRefState.deferredErr instanceof RuntimeException)throw (RuntimeException)postWaitRefState.deferredErr;\n"
        "                        throw new IllegalStateException(\"Provider validation failed\",postWaitRefState.deferredErr);\n"
        "                    }\n"
        "                    postWaitOk=true;\n"
        "                }finally{\n"
        "                    if(postWaitReusingArmed)REUSING_HANDLE.remove();\n"
        "                    if(postWaitRefArmed)REF_STATE.remove();\n"
        "                }\n"
        "            }catch(Throwable err){\n"
        "                postWaitErr=err;\n"
        "                throw err;\n"
        "            }finally{\n"
        "                if(!postWaitOk){\n"
        "                    boolean uncertain=postWaitEntered&&isHandleCloseUncertain(c.closeFlags,postWaitErr);\n"
        "                    synchronized(connections){\n"
        "                        if(postWaitEntered&&connections.get(token)==c){\n"
        "                            byAuthority.remove(c.authority,c);\n"
        "                            c.leaseClosed=true;\n"
        "                            if(uncertain)c.closeUncertain=true;\n"
        "                        }\n"
        "                        c.activeHandleChecks--;\n"
        "                        connections.notifyAll();\n"
        "                    }\n"
        "                }\n"
        "            }\n"
        "            boolean closeSoleOffPostWait=false;\n"
        "            synchronized(connections){\n"
        "                c.activeHandleChecks--;\n"
        "                connections.notifyAll();\n"
        "                if(connections.get(token)!=c||c.retiring||c.leaseClosed||c.closeUncertain||c.activeHandleChecks>0)\n"
        "                    throw new IllegalStateException(\"Provider connection retired during validation\");\n"
        "                if(false){",
        "15d3d-4 post-wait single-holder OFF closed sole binding matching main",
    ),
    (
        "M2_acquire_fails_during_inflight_close",
        RUNTIME,
        "                while(hasInFlightColdOpen(authority)||hasClosingHandleCheck(authority)||hasInFlightClose(authority)){\n"
        "                    try{connections.wait();}",
        "                while(hasInFlightColdOpen(authority)||hasClosingHandleCheck(authority)){\n"
        "                    try{connections.wait();}",
        "15d26 acquire() waited for in-flight healthy close() and opened fresh lease cleanly",
    ),
    (
        "M2_acquire_steals_remove_close",
        RUNTIME,
        "                if(target.retiring){\n"
        "                    if(!target.retryingClose&&target.ownerCloseWaiters==0&&target.activeHandleChecks==0){",
        "                if(target.retiring){\n"
        "                    if(!target.retryingClose&&target.activeHandleChecks==0){",
        "15d27 retryStuckCloseIfOn did NOT steal close from waiting owner remove()",
    ),
    (
        "M2_retry_stuck_close_double_closes_clean",
        RUNTIME,
        "                        if(target.leaseClosed&&!target.closeUncertain){\n"
        "                            byAuthority.remove(target.authority,target);\n"
        "                            connections.remove(target.token,target);\n"
        "                            connections.notifyAll();\n"
        "                            removedClean=true;\n"
        "                        }else{",
        "                        if(false){\n"
        "                            byAuthority.remove(target.authority,target);\n"
        "                            connections.remove(target.token,target);\n"
        "                            connections.notifyAll();\n"
        "                            removedClean=true;\n"
        "                        }else{",
        "15d24 retryStuckCloseIfOn removed retiring+leaseClosed cleanly with zero duplicate close()",
    ),
    (
        "M2_t1_race_false_ise",
        RUNTIME,
        "                boolean acted=retryStuckCloseIfOn(retiring);\n"
        "                if(!acted){",
        "                boolean acted=retryStuckCloseIfOn(retiring);\n"
        "                if(false){",
        "15d29 concurrent acquire() racing on T1 waited for winner close() instead of throwing false ISE",
    ),
    (
        "M2_retire_ignores_ref_commit_waiters",
        RUNTIME,
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0||target.refCommitWaiters>0){",
        "                    if(target.reuseSeq!=expectedSeq\n"
        "                            ||target.activeHandleChecks>0||target.activeReuses>0){",
        "15d22 cross-gen retire waited for parked refCommitWaiters before retiring A",
    ),
    (
        "M2_evict_ignores_active_reuse",
        RUNTIME,
        "                        &&connections.get(cached.token)==cached&&cached.activeHandleChecks==0\n"
        "                        &&cached.activeReuses==0&&cached.refCommitWaiters==0",
        "                        &&connections.get(cached.token)==cached&&cached.activeHandleChecks==0",
        "15d23 eviction skipped closing lease while concurrent reuse held activeReuses>0",
    ),
    (
        "M2_client_acquire_close_fail_swallowed",
        RUNTIME,
        "                    boolean closeFailed = tracked.opened && isHandleCloseUncertain(tracked.closeFlags, acquireErr);\n"
        "                    if (closeFailed) {",
        "                    boolean closeFailed = false;\n"
        "                    if (closeFailed) {",
        "15f3 client.acquire() suppressed close Error propagated and blocked authority while failing",
    ),
    (
        "M2_client_acquire_error_close_drops_pending",
        RUNTIME,
        "                        synchronized (connections) {\n"
        "                            parkPendingBindingLocked(tracked, authority);\n"
        "                            releaseColdOpenLocked(coldSlot);\n"
        "                            coldSlot = -1;\n"
        "                        }",
        "                        synchronized (connections) {\n"
        "                            if (!(recordedCloseErr instanceof Error)) parkPendingBindingLocked(tracked, authority);\n"
        "                            releaseColdOpenLocked(coldSlot);\n"
        "                            coldSlot = -1;\n"
        "                        }",
        "15f3 client.acquire() suppressed close Error propagated and blocked authority while failing",
    ),
    (
        "M2_client_acquire_error_swallows_close_rt",
        RUNTIME,
        "                        RuntimeException rt = (recordedCloseErr instanceof RuntimeException)\n"
        "                                ? (RuntimeException) recordedCloseErr\n"
        "                                : firstSuppressedRuntime(acquireErr);\n"
        "                        if (rt != null) {\n"
        "                            if (rt != acquireErr) {\n"
        "                                try { rt.addSuppressed(acquireErr); } catch (Throwable ignored) {}\n"
        "                            }\n"
        "                            throw rt;\n"
        "                        }\n"
        "                        if (acquireErr instanceof Error) throw (Error) acquireErr;",
        "                        if (acquireErr instanceof Error) throw (Error) acquireErr;\n"
        "                        RuntimeException rt = (recordedCloseErr instanceof RuntimeException)\n"
        "                                ? (RuntimeException) recordedCloseErr\n"
        "                                : firstSuppressedRuntime(acquireErr);\n"
        "                        if (rt != null) {\n"
        "                            if (rt != acquireErr) {\n"
        "                                try { rt.addSuppressed(acquireErr); } catch (Throwable ignored) {}\n"
        "                            }\n"
        "                            throw rt;\n"
        "                        }",
        "15f8 client.acquire() Error primary surfaced recoverable close RuntimeException instead of swallowing it",
    ),
    (
        "M2_client_acquire_nosuppression_swallows_close_rt",
        RUNTIME,
        "                        RuntimeException rt = (recordedCloseErr instanceof RuntimeException)\n"
        "                                ? (RuntimeException) recordedCloseErr\n"
        "                                : firstSuppressedRuntime(acquireErr);",
        "                        RuntimeException rt = firstSuppressedRuntime(acquireErr);",
        "15f9 client.acquire() suppression-disabled primary Error still surfaced recoverable close RuntimeException",
    ),
    (
        "M2_cold_handle_nosuppression_swallows_close_rt",
        RUNTIME,
        "                            RuntimeException rt=(recordedCloseErr instanceof RuntimeException)\n"
        "                                    ?(RuntimeException)recordedCloseErr\n"
        "                                    :firstSuppressedRuntime(failure);",
        "                            RuntimeException rt=firstSuppressedRuntime(failure);",
        "15f9b cold-start lease.handle() suppression-disabled primary Error still surfaced recoverable close RuntimeException",
    ),
    (
        "M2_preopen_oom_parks_sentinel",
        RUNTIME,
        "                    boolean closeFailed = tracked.opened && isHandleCloseUncertain(tracked.closeFlags, acquireErr);",
        "                    boolean closeFailed = isCloseUncertain(acquireErr);",
        "15f4 pre-transport.open() OOM did NOT park pending close",
    ),
    (
        "M2_postopen_clean_close_oom_parks_sentinel",
        RUNTIME,
        "                    boolean closeFailed = tracked.opened && isHandleCloseUncertain(tracked.closeFlags, acquireErr);",
        "                    boolean closeFailed = tracked.opened && isCloseUncertain(acquireErr);",
        "15f5 post-open OOM with clean binding.close() did NOT park pending close",
    ),
    (
        "M2_cold_handle_clean_close_oom_parks_sentinel",
        RUNTIME,
        "                        boolean uncertain=tracked.opened&&isHandleCloseUncertain(tracked.closeFlags,failure);",
        "                        boolean uncertain=isCloseUncertain(failure);",
        "15f6 cold-start lease.handle() primary OOM with clean close did NOT park pending close",
    ),
    (
        "M2_cold_commits_eof_closed_channel",
        RUNTIME,
        "                            try {\n"
        "                                REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                                finalColdEntered = true;\n"
        "                                lease.handle();\n"
        "                            } finally {",
        "                            try {\n"
        "                                REUSING_HANDLE.set(Boolean.TRUE);\n"
        "                                finalColdEntered = true;\n"
        "                                if (false) lease.handle();\n"
        "                            } finally {",
        "15c6 cold-start EOF during requireAuthorityOwnerCurrent did NOT cache dead lease",
    ),
    (
        "M2_no_byAuthority_cleanup_remove",
        RUNTIME,
        "                c.retiring=true;\n"
        "                byAuthority.remove(c.authority,c);",
        "                c.retiring=true;",
        "remove() cleared byAuthority slot",
    ),
    (
        "M2_no_byAuthority_cleanup_died",
        RUNTIME,
        "            synchronized(connections){retire=connections.get(token);if(retire==null)return false;byAuthority.remove(retire.authority,retire);",
        "            synchronized(connections){retire=connections.get(token);if(retire==null)return false;",
        "died() cleared byAuthority slot",
    ),
    (
        "M2_reuse_ignores_content_revocation",
        RUNTIME,
        "                                                if(!adapter.core.GmsM403Flags.content()){\n"
        "                                                    contentDisabled=true;\n"
        "                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&existing.activeHandleChecks==0&&existing.refCommitWaiters==0\n"
        "                                                        &&!hasPendingClose(authority)\n"
        "                                                        &&expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                                                    if(!holdingCommitGate){",
        "                                                if(false){\n"
        "                                                    contentDisabled=true;\n"
        "                                                }else if(byAuthority.get(authority)==existing&&!existing.retiring&&!existing.leaseClosed\n"
        "                                                        &&!existing.closeUncertain&&!existing.retryingClose\n"
        "                                                        &&existing.activeHandleChecks==0&&existing.refCommitWaiters==0\n"
        "                                                        &&!hasPendingClose(authority)\n"
        "                                                        &&expectedIdentity.equals(existing.leaseIdentity)){\n"
        "                                                    if(stable)existing.stable++;else existing.unstable++;existing.reuseSeq++;return reused;\n"
        "                                                }else if(false){\n"
        "                                                    if(!holdingCommitGate){",
        "7d pre-commit content=OFF revocation rejects reuse",
    ),
    (
        "M2_mid_reuse_off_kills_existing_lease",
        RUNTIME,
        "                                            if(!contentDisabled&&!interrupted&&!waitedForRef){\n"
        "                                                if(!adapter.core.GmsM403Flags.content()){\n"
        "                                                    contentDisabled=true;\n"
        "                                                }",
        "                                            if(!contentDisabled&&!interrupted&&!waitedForRef){\n"
        "                                                if(!adapter.core.GmsM403Flags.content()){\n"
        "                                                    died(existing.token);throw new SecurityException(\"Provider route disabled\");\n"
        "                                                }",
        "7d pre-commit OFF did NOT kill caller 1's already-issued lease",
    ),
    (
        "M2_registered_lease_selfdestructs_on_off",
        RUNTIME,
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            if (!adapter.core.GmsM403Flags.content()) throw new SecurityException(\"Provider route disabled\");\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "mid-reuse isAlive->isCurrent OFF did NOT kill caller 1's already-issued lease",
    ),
    (
        "M2_reuse_iscurrent_calls_session_on_off",
        RUNTIME,
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            session.requireCurrent();\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "7c sole-flag content=OFF before isCurrent did NOT kill caller 1's live lease",
    ),
    (
        "M2_reuse_iscurrent_transient_ise_kills_lease",
        RUNTIME,
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "        if (Boolean.TRUE.equals(REUSING_HANDLE.get())) {\n"
        "            resolved.requireEnabledCurrent();\n"
        "            return provider.installation.equals(resolved.identity.leaseIdentity());\n"
        "        }",
        "15g3 transient BMS ISE during reuse isCurrent did NOT kill caller 1's live lease",
    ),
    (
        "M2_positive_ref_allowed_when_off",
        RUNTIME,
        "    private static boolean isContentEnabled() {\n"
        "        return adapter.core.GmsM403Flags.content();\n"
        "    }",
        "    private static boolean isContentEnabled() {\n"
        "        return true;\n"
        "    }",
        "OFF rejects positive ref() matching main",
    ),
    (
        "M2_crossgen_retire_deletes_clean_closed_token",
        RUNTIME,
        "                if(connections.get(target.token)==target&&byAuthority.get(target.authority)==target\n"
        "                        &&!target.retiring&&!target.leaseClosed&&!target.retryingClose){",
        "                if(connections.get(target.token)==target){",
        "15d8 old-gen cleanly closed token still allows ref(-1,+1) after cross-gen acquire",
    ),
    (
        "M2_cold_open_ignores_closing_handle_check",
        RUNTIME,
        "                while(hasInFlightColdOpen(authority)||hasClosingHandleCheck(authority)||hasInFlightClose(authority)){\n"
        "                    try{connections.wait();}",
        "                while(hasInFlightColdOpen(authority)||hasInFlightClose(authority)){\n"
        "                    try{connections.wait();}",
        "15d9 acquire waited for unpublished close result and opened zero duplicate binding",
    ),
    (
        "M2_precheck_ise_evicts_healthy_lease",
        RUNTIME,
        "            session = GmsM403Runtime.session();\n"
        "            session.requireCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);\n"
        "            throw denied;\n"
        "        } catch (IllegalStateException unverified) {\n"
        "            if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n"
        "            return null;\n"
        "        }",
        "            session = GmsM403Runtime.session();\n"
        "            session.requireCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);\n"
        "            throw denied;\n"
        "        } catch (IllegalStateException unverified) {\n"
        "            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);\n"
        "            if (!GmsProviderDirectory.ordinaryAcquisition()) throw unverified;\n"
        "            return null;\n"
        "        }",
        "15g1 OFF->ON session M4-03 disabled did NOT evict live lease",
    ),
    (
        "M2_postreuse_ise_evicts_healthy_lease",
        RUNTIME,
        "                        }catch(IllegalStateException unverified){\n"
        "                            if(isCloseUncertain(unverified))throw unverified;\n"
        "                            if(!adapter.core.GmsM403Flags.content())throw new SecurityException(\"Provider route disabled\");\n"
        "                            if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;\n"
        "                            return null;\n"
        "                        }",
        "                        }catch(IllegalStateException unverified){\n"
        "                            if(isCloseUncertain(unverified))throw unverified;\n"
        "                            if(!adapter.core.GmsM403Flags.content())throw new SecurityException(\"Provider route disabled\");\n"
        "                            evictReuseOnExit=true;\n"
        "                            if(!GmsProviderDirectory.ordinaryAcquisition())throw unverified;\n"
        "                            return null;\n"
        "                        }",
        "15g2 transient post-reuse BMS ISE did NOT evict live lease",
    ),
    (
        "M2_reuse_skips_session_current",
        RUNTIME,
        "                                        session.requireCurrent();\n"
        "                                        boolean waitedForRef=false;",
        "                                        boolean waitedForRef=false;",
        "session retirement during handle() rejects reuse",
    ),
    (
        "M2_singleflight_allows_concurrent_cold",
        RUNTIME,
        "                while(hasInFlightColdOpen(authority)||hasClosingHandleCheck(authority)||hasInFlightClose(authority)){\n"
        "                    try{connections.wait();}",
        "                while(hasClosingHandleCheck(authority)||hasInFlightClose(authority)){\n"
        "                    try{connections.wait();}",
        "11 single-flight opened strictly 1 binding across 3 concurrent cold callers",
    ),
    (
        "M2_singleflight_blocks_unrelated_authority",
        RUNTIME,
        "    private static boolean hasInFlightColdOpen(String authority) {\n"
        "        for (int i = 0; i < MAX_CONNECTIONS; i++) {\n"
        "            if (authority.equals(inFlightColdAuthorities[i])) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }",
        "    private static boolean hasInFlightColdOpen(String authority) {\n"
        "        for (int i = 0; i < MAX_CONNECTIONS; i++) {\n"
        "            if (inFlightColdAuthorities[i] != null) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }",
        "13f unrelated colliding-stripe authority com.google.provider.9 ran concurrently with com.google.provider.62",
    ),
    (
        "M2_cold_commit_skips_recheck",
        RUNTIME,
        "                    try {\n"
        "                        requireAuthorityOwnerCurrent(authority, resolved, expectedIdentity);\n"
        "                        session.requireCurrent();\n"
        "                    } catch (IllegalStateException unverified) {",
        "                    try {\n"
        "                        session.requireCurrent();\n"
        "                    } catch (IllegalStateException unverified) {",
        "13a2 pre-commit recheck rejected stale gen1",
    ),
    (
        "M2_loser_close_drops_ownership",
        RUNTIME,
        "                        synchronized(connections){\n"
        "                            if(uncertain){\n"
        "                                parkPendingCloseLocked(lease,authority,false,tracked.closeFlags);\n"
        "                            }\n"
        "                            releaseColdOpenLocked(coldSlot);\n"
        "                            coldSlot=-1;\n"
        "                        }",
        "                        synchronized(connections){\n"
        "                            releaseColdOpenLocked(coldSlot);\n"
        "                            coldSlot=-1;\n"
        "                        }",
        "12 concurrent waiter blocked by pendingCloses",
    ),
    (
        "M2_pending_close_identity_equals",
        RUNTIME,
        "    private static boolean hasPendingClose(String authority) {\n"
        "        for (int i = 0; i < MAX_CONNECTIONS; i++) {\n"
        "            PendingClose p = pendingCloses[i];\n"
        "            if (p.authority != null && authority.equals(p.authority)) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }",
        "    private static boolean hasPendingClose(String authority) {\n"
        "        for (int i = 0; i < MAX_CONNECTIONS; i++) {\n"
        "            PendingClose p = pendingCloses[i];\n"
        "            if (p.authority != null && authority == p.authority) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }",
        "12b T1 blocked new cold open",
    ),
    (
        "M2_pending_close_allows_second_live",
        RUNTIME,
        "    private static boolean hasPendingClose(String authority) {\n"
        "        for (int i = 0; i < MAX_CONNECTIONS; i++) {\n"
        "            PendingClose p = pendingCloses[i];\n"
        "            if (p.authority != null && authority.equals(p.authority)) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }",
        "    private static boolean hasPendingClose(String authority) {\n"
        "        return false;\n"
        "    }",
        "12 concurrent waiter blocked by pendingCloses",
    ),
    (
        "M2_cap_ignores_pending_closes",
        RUNTIME,
        "                    if(connections.size()+pendingCloseCount+inFlightColdOpens>=MAX_CONNECTIONS)",
        "                    if(connections.size()+inFlightColdOpens>=MAX_CONNECTIONS)",
        "12c 128 connection limit counts pendingCloses",
    ),
    (
        "M2_concurrent_cold_exceeds_128",
        RUNTIME,
        "                    if(connections.size()+pendingCloseCount+inFlightColdOpens>=MAX_CONNECTIONS)",
        "                    if(connections.size()+pendingCloseCount>=MAX_CONNECTIONS)",
        "12d concurrent cold open at 127+1 rejected before opening",
    ),
    (
        "M2_reuse_handle_close_fail_double_closes",
        RUNTIME,
        "                    }catch(IOException stale){\n"
        "                        if(handleCloseUncertain||stale.getSuppressed().length>0){\n"
        "                            throw new IllegalStateException(\"Provider lease close failed during reuse\",stale);\n"
        "                        }\n"
        "                    }catch(SecurityException revoked){",
        "                    }catch(IOException stale){\n"
        "                        if(handleCloseUncertain||stale.getSuppressed().length>0){\n"
        "                            died(existing.token);\n"
        "                            throw new IllegalStateException(\"Provider lease close failed during reuse\",stale);\n"
        "                        }\n"
        "                    }catch(SecurityException revoked){",
        "5b reuse handle()+close() failure did NOT double-close binding",
    ),
    (
        "M2_retiring_close_fail_opens_duplicate",
        RUNTIME,
        "    private static Connection findRetiring(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if ((c.retiring || c.closeUncertain) && authority.equals(c.authority)) return c;\n"
        "        }\n"
        "        return null;\n"
        "    }",
        "    private static Connection findRetiring(String authority) {\n"
        "        return null;\n"
        "    }",
        "acquire() refused to open duplicate live binding while retiring close still failing",
    ),
    (
        "M2_retiring_active_handle_bypasses_acquire",
        RUNTIME,
        "    private static boolean hasClosingHandleCheck(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if ((c.leaseClosed || c.retiring) && c.activeHandleChecks > 0 && authority.equals(c.authority)) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }\n"
        "    private static boolean hasInFlightClose(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if ((c.retryingClose || c.ownerCloseWaiters > 0) && authority.equals(c.authority)) return true;\n"
        "        }",
        "    private static boolean hasClosingHandleCheck(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if (c.leaseClosed && c.activeHandleChecks > 0 && authority.equals(c.authority)) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }\n"
        "    private static boolean hasInFlightClose(String authority) {\n"
        "        for (Connection c : connections.values()) {\n"
        "            if (c.retryingClose && authority.equals(c.authority)) return true;\n"
        "        }",
        "15d15 acquire waited on retiring+activeHandleChecks before T1 released",
    ),
    (
        "M2_ref_commit_caps_healthy_concurrency",
        RUNTIME,
        "                    while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed&&c.activeHandleChecks>0){\n"
        "                        try{connections.wait();}\n"
        "                        catch(InterruptedException ie){\n"
        "                            Thread.currentThread().interrupt();\n"
        "                            throw new IllegalStateException(\"Provider validation interrupted\",ie);\n"
        "                        }\n"
        "                    }",
        "                    int _cap=0;while(connections.get(token)==c&&!c.retiring&&!c.leaseClosed&&c.activeHandleChecks>0&&++_cap<8){\n"
        "                        try{connections.wait();}\n"
        "                        catch(InterruptedException ie){\n"
        "                            Thread.currentThread().interrupt();\n"
        "                            throw new IllegalStateException(\"Provider validation interrupted\",ie);\n"
        "                        }\n"
        "                    }",
        "15d16 all 12 concurrent healthy ref(+1,0) threads succeeded with zero false ISE",
    ),
    (
        "M2_retry_close_orphans_retiring_token",
        RUNTIME,
        "                    target.retryingClose=false;\n"
        "                    target.closeUncertain=false;\n"
        "                    connections.remove(target.token,target);\n"
        "                    connections.notifyAll();",
        "                    target.retryingClose=false;\n"
        "                    target.closeUncertain=false;\n"
        "                    if(false)connections.remove(target.token,target);\n"
        "                    connections.notifyAll();",
        "15d2 T1 retry close freed old token and slot cleanly",
    ),
    (
        "M2_c4_t1_retry_keeps_nonretiring_slot",
        RUNTIME,
        "                    target.retryingClose=false;\n"
        "                    target.closeUncertain=false;\n"
        "                    connections.remove(target.token,target);\n"
        "                    connections.notifyAll();",
        "                    target.retryingClose=false;\n"
        "                    target.closeUncertain=false;\n"
        "                    if(target.retiring)connections.remove(target.token,target);\n"
        "                    connections.notifyAll();",
        "15d2 T1 retry close freed old token and slot cleanly",
    ),
    (
        "M2_on_to_off_kills_existing_lease",
        RUNTIME,
        "        if (!adapter.core.GmsM403Flags.content()) throw new SecurityException(\"Provider route disabled\");",
        "        if (!adapter.core.GmsM403Flags.content()) {Connection c;synchronized(connections){c=byAuthority.get(authority);}if(c!=null)died(c.token);throw new SecurityException(\"Provider route disabled\");}",
        "ON->OFF did NOT prematurely close already-issued lease",
    ),
    (
        "M2_dir_absent_keeps_stale_cache",
        RUNTIME,
        "        if(resolved==null){\n"
        "            evictIfSameConnectionAndSeq(authority, cachedBeforeResolve, seqBeforeResolve);\n"
        "            return null;\n"
        "        }",
        "        if(resolved==null){\n"
        "            return null;\n"
        "        }",
        "absent directory evicted stale cached lease",
    ),
    (
        "M2_reuse_skips_enabled_recheck",
        RUNTIME,
        "                                        resolved.requireEnabledCurrent();\n"
        "                                        evictOnSec=false;",
        "                                        evictOnSec=false;",
        "13e3 owner disabled during handle() rejected independently by requireEnabledCurrent",
    ),
    (
        "M2_reuse_skips_trust_recheck",
        RUNTIME,
        "                                        if(resolved.identity.uid!=session.identity.uid\n"
        "                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))\n"
        "                                            throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");",
        "                                        // skipped mid-reuse trust recheck",
        "cross-UID trust revoked during handle() rejects reuse",
    ),
    (
        "M2_reuse_wait_skips_trust_recheck",
        RUNTIME,
        "                                        if(resolved.identity.uid!=session.identity.uid\n"
        "                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))\n"
        "                                            throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");\n"
        "                                        session.requireCurrent();\n"
        "                                        boolean waitedForRef=false;",
        "                                        if(commitPass==0&&resolved.identity.uid!=session.identity.uid\n"
        "                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))\n"
        "                                            throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");\n"
        "                                        session.requireCurrent();\n"
        "                                        boolean waitedForRef=false;",
        "15c3 cross-UID trust revoked during activeHandleChecks wait rejected on pass-2 recheck",
    ),
    (
        "M2_reuse_trust_before_resolve",
        RUNTIME,
        "                                        resolved.requireEnabledCurrent();\n"
        "                                        evictOnSec=false;\n"
        "                                        GmsProviderDirectory.Resolved currentOwner=resolveAuthorityRetrySnapshot(authority);\n"
        "                                        evictOnSec=true;\n"
        "                                        if(currentOwner==null||!currentOwner.enabled\n"
        "                                                ||!expectedIdentity.equals(leaseOwnerKey(currentOwner))){\n"
        "                                            throw new SecurityException(\"Provider authority owner changed\");\n"
        "                                        }\n"
        "                                        if(resolved.identity.uid!=session.identity.uid\n"
        "                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))\n"
        "                                            throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");",
        "                                        if(resolved.identity.uid!=session.identity.uid\n"
        "                                                &&!crossUidProviderTrusted(authority,session.identity,resolved))\n"
        "                                            throw new SecurityException(\"UNSUPPORTED_CROSS_UID_PROVIDER_PERMISSION_BACKEND\");\n"
        "                                        resolved.requireEnabledCurrent();\n"
        "                                        evictOnSec=false;\n"
        "                                        GmsProviderDirectory.Resolved currentOwner=resolveAuthorityRetrySnapshot(authority);\n"
        "                                        evictOnSec=true;\n"
        "                                        if(currentOwner==null||!currentOwner.enabled\n"
        "                                                ||!expectedIdentity.equals(leaseOwnerKey(currentOwner))){\n"
        "                                            throw new SecurityException(\"Provider authority owner changed\");\n"
        "                                        }",
        "15c5 cross-UID trust revoked during final resolve() rejected before commit",
    ),
    (
        "M2_precheck_denial_keeps_stale_cache",
        RUNTIME,
        "            resolved.requireEnabledCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            evictIfSameConnectionAndIdentityAndSeq(authority, cachedBeforePrecheck, expectedIdentity, seqBeforePrecheck);\n"
        "            throw denied;",
        "            resolved.requireEnabledCurrent();\n"
        "        } catch (SecurityException denied) {\n"
        "            throw denied;",
        "untrusted cross-UID opened zero leases and evicted cached lease",
    ),
]

STUBS = {
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/Binder.java": "package android.os; public class Binder implements IBinder { public static int getCallingUid() { return Process.myUid(); } public static int getCallingPid() { return 4242; } }",
    "android/os/Process.java": "package android.os; public class Process { public static int myUid() { return 20010054; } }",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static final int USER_CURRENT=-2, USER_CURRENT_OR_SELF=-3; public static int getUserId(int uid) { return uid / 100000; } }",
    "android/content/IContentProvider.java": "package android.content; import android.os.IBinder; public interface IContentProvider { IBinder asBinder(); }",
    "android/content/ContentProviderNative.java": """package android.content;
import android.os.IBinder;
public final class ContentProviderNative {
    public static IContentProvider asInterface(IBinder b) {
        return b == null ? null : () -> b;
    }
}
""",
    "android/content/pm/ApplicationInfo.java": "package android.content.pm; public class ApplicationInfo { public String packageName; public int uid; public boolean enabled = true; }",
    "android/content/pm/ProviderInfo.java": """package android.content.pm;
public class ProviderInfo {
    public String authority, name, packageName, processName;
    public String readPermission, writePermission;
    public boolean exported = true, enabled = true, forceUriPermissions;
    public Object[] pathPermissions;
    public ApplicationInfo applicationInfo = new ApplicationInfo();
}
""",
    "android/app/ContentProviderHolder.java": """package android.app;
import android.content.IContentProvider;
import android.content.pm.ProviderInfo;
import android.os.IBinder;
public class ContentProviderHolder {
    public ProviderInfo info;
    public IContentProvider provider;
    public IBinder connection;
    public boolean noReleaseNeeded;
    public ContentProviderHolder(ProviderInfo info) { this.info = info; }
}
""",
    "android/app/Application.java": "package android.app; public class Application {}",
    "android/app/ActivityThread.java": "package android.app; public class ActivityThread { public static Application currentApplication() { return new Application(); } }",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public final class GmsM403Flags {
    public static volatile boolean contentEnabled = true;
    public static volatile Runnable onContentCheck = null;
    public static boolean content() {
        Runnable hook = onContentCheck;
        if (hook != null) hook.run();
        return contentEnabled;
    }
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.activity.D2HandleTransport;
import adapter.packagemanager.BmsInstallationIdentity;
import android.os.IBinder;
public final class GmsM403Runtime {
    public static D2HandleTransport<IBinder> transport;
    public static volatile boolean sessionCurrent = true;
    public static volatile boolean otherM403Enabled = true;
    public static volatile Runnable onBeforeSession = null;
    public static volatile Runnable onAfterSessionThrow = null;
    public static BmsInstallationIdentity caller = new BmsInstallationIdentity(
            "com.android.vending", 20010054, 100L, 100L, "/data/vending", "pin-vending");
    public static volatile Runnable onAfterSessionCurrent = null;
    public static final class Session {
        public final BmsInstallationIdentity identity;
        public final String process;
        public final int user = 200;
        Session(BmsInstallationIdentity id) { this.identity = id; this.process = id.packageName; }
        public void requireCurrent() {
            if (!sessionCurrent) throw new SecurityException("session retired");
            if (!GmsM403Flags.contentEnabled && !otherM403Enabled) throw new IllegalStateException("M4-03 disabled");
            Runnable hook = onAfterSessionCurrent;
            if (hook != null) hook.run();
        }
    }
    public static Session session() {
        Runnable hook = onBeforeSession;
        if (hook != null) hook.run();
        Session s = new Session(caller);
        try {
            s.requireCurrent();
        } catch (RuntimeException err) {
            Runnable after = onAfterSessionThrow;
            if (after != null) after.run();
            throw err;
        }
        return s;
    }
    public static void markProvidersUsed() {}
    public static D2HandleTransport<IBinder> transport() { return transport; }
}
""",
    "adapter/activity/D2RemoteServiceBindings.java": """package adapter.activity;
import android.app.Application;
public final class D2RemoteServiceBindings {
    public static Object startAndGetListenerIdentity(Application app, String proc) { return new Object(); }
    public static boolean isCurrentListener(Object id) { return id != null; }
}
""",
    "adapter/activity/D2AndroidHandleTransport.java": """package adapter.activity;
import android.os.IBinder;
import java.io.IOException;
public final class D2AndroidHandleTransport {
    public static D2HandleTransport.Registration register(
            D2HandleTransport<IBinder> t, D2HandleTransport.Kind k, D2ServiceRouter.Target target,
            D2HandleTransport.EndpointFactory<IBinder> factory, Object listenerId) throws IOException {
        return t.register(k, target, factory);
    }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
public final class PackageManagerAdapter {
    public static boolean gmsInstallationEnabled(String pkg) { return true; }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": """package adapter.packagemanager;
public final class AndroidPackageResolver {
    public static boolean isEnabledNow(android.content.pm.ProviderInfo info) { return info != null && info.enabled; }
}
""",
    "adapter/packagemanager/GmsPackageTrust.java": """package adapter.packagemanager;
public final class GmsPackageTrust {
    public static volatile boolean allowProvider = true;
    public static BmsInstallationIdentity currentIdentity(String pkg) {
        return new BmsInstallationIdentity(pkg, 20010053, 10L, 10L, "/data/" + pkg, "pin-gms");
    }
    public static boolean provider(BmsInstallationIdentity caller, BmsInstallationIdentity owner, boolean exported) {
        return allowProvider && exported;
    }
    public static boolean publicGmsChimeraProvider(String authority, BmsInstallationIdentity caller,
            BmsInstallationIdentity owner, String providerPackage, boolean exported,
            boolean unprotected, boolean completeCatalogue) {
        return false;
    }
}
""",
    "adapter/packagemanager/GmsProviderDirectory.java": """package adapter.packagemanager;
import android.content.pm.ProviderInfo;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
public final class GmsProviderDirectory {
    public static final Map<String, Resolved> map = new HashMap<>();
    public static final Set<String> collisionAuthorities = Collections.newSetFromMap(new ConcurrentHashMap<>());
    public static final Set<String> disabledOwners = Collections.newSetFromMap(new ConcurrentHashMap<>());
    public static volatile boolean ordinary = false;
    public static volatile RuntimeException resolveFailure = null;
    public static volatile Runnable onRequireEnabled = null;
    public static volatile Runnable onAfterRequireEnabled = null;
    public static volatile Runnable onAfterResolve = null;
    public static final class Resolved {
        public final ProviderInfo info;
        public final BmsInstallationIdentity identity;
        public volatile boolean enabled;
        public Resolved(ProviderInfo info, BmsInstallationIdentity identity, boolean enabled) {
            this.info = info; this.identity = identity; this.enabled = enabled;
        }
        public void requireEnabledCurrent() {
            Runnable hook = onRequireEnabled;
            if (hook != null) hook.run();
            if (!enabled || disabledOwners.contains(info.authority)) throw new SecurityException("disabled");
            // Matches production GmsProviderDirectory.Resolved.requireEnabledCurrent(): checks this package's
            // own BMS identity/enabled state, NOT cross-package authority collisions (those require resolve()).
            Resolved current = map.get(info.authority);
            if (current != null && identity.packageName.equals(current.identity.packageName)
                    && !identity.equals(current.identity)) {
                throw new SecurityException("generation changed");
            }
            Runnable afterHook = onAfterRequireEnabled;
            if (afterHook != null) afterHook.run();
        }
    }
    public static Resolved resolve(String authority) {
        RuntimeException err = resolveFailure;
        if (err != null) throw err;
        if (collisionAuthorities.contains(authority)) {
            throw new SecurityException("Provider authority collision");
        }
        Resolved r = map.get(authority);
        Runnable hook = onAfterResolve;
        if (hook != null) hook.run();
        return r;
    }
    public static Resolved requireResolved(String authority) {
        Resolved r = resolve(authority);
        if (r == null) throw new SecurityException("absent");
        return r;
    }
    public static boolean ordinaryAcquisition() { return ordinary; }
}
""",
}

DRIVER = """package adapter.contentprovider;
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsPackageTrust;
import adapter.packagemanager.GmsProviderDirectory;
import android.app.ContentProviderHolder;
import android.content.pm.ProviderInfo;
import android.os.Binder;
import android.os.IBinder;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

public final class M2LeaseDedupDriver {
    static int checks;
    static void check(boolean ok, String what) {
        checks++;
        if (!ok) throw new AssertionError("FAIL: " + what);
    }
    static void denied(Runnable r, String what) {
        try {
            r.run();
            throw new AssertionError("FAIL expected SecurityException: " + what);
        } catch (SecurityException expected) {
            checks++;
        }
    }

    static final class FakeBinding implements D2HandleTransport.Binding<IBinder> {
        final int ownerUid;
        final IBinder binder = new Binder();
        volatile boolean alive = true;
        volatile boolean failClose = false;
        volatile RuntimeException failCloseRuntime = null;
        volatile Error failCloseError = null;
        volatile boolean failCloseErrorOnce = false;
        int closes;
        volatile int isAliveCalls;
        Runnable onHandle;
        Runnable onIsAlive;
        Runnable onClose;
        FakeBinding(int ownerUid) { this.ownerUid = ownerUid; }
        @Override public IBinder handle() {
            if (onHandle != null) onHandle.run();
            return binder;
        }
        @Override public D2ServiceRouter.Peer peer() { return new D2ServiceRouter.Peer(ownerUid, 77); }
        @Override public boolean isAlive() {
            isAliveCalls++;
            Runnable h = onIsAlive;
            if (h != null) h.run();
            return alive;
        }
        @Override public void close() {
            closes++;
            Error err = failCloseError;
            if (err != null) {
                if (failCloseErrorOnce) failCloseError = null;
                throw err;
            }
            RuntimeException rtErr = failCloseRuntime;
            if (rtErr != null) throw rtErr;
            if (failClose) throw new IllegalStateException("close unknown");
            alive = false;
            Runnable h = onClose;
            if (h != null) h.run();
        }
    }

    static final class FakeTransport implements D2HandleTransport<IBinder> {
        volatile int opens;
        volatile Runnable onOpen;
        volatile java.util.function.Consumer<FakeBinding> onCreated;
        final List<FakeBinding> bindings = new ArrayList<>();
        @Override public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind,
                D2ServiceRouter.Target target, String action) throws IOException {
            Runnable hook = onOpen;
            if (hook != null) hook.run();
            FakeBinding b = new FakeBinding(target.owner.uid);
            var c = onCreated;
            if (c != null) c.accept(b);
            synchronized (this) {
                opens++;
                if (opens > 512) throw new AssertionError("repeated cold open livelock opens=" + opens);
                bindings.add(b);
            }
            return b;
        }
        @Override public Registration register(Kind kind, D2ServiceRouter.Target target,
                EndpointFactory<IBinder> factory) {
            return () -> {};
        }
    }

    static GmsProviderDirectory.Resolved makeResolved(String auth, String pkg, int uid, long installTime) {
        ProviderInfo info = new ProviderInfo();
        info.authority = auth;
        info.name = pkg + ".Provider";
        info.packageName = pkg;
        info.processName = pkg;
        info.exported = true;
        info.enabled = true;
        info.applicationInfo.packageName = pkg;
        info.applicationInfo.uid = uid;
        BmsInstallationIdentity id = new BmsInstallationIdentity(
                pkg, uid, installTime, installTime, "/data/" + pkg, "pin-" + pkg);
        return new GmsProviderDirectory.Resolved(info, id, true);
    }

    public static void main(String[] args) throws Exception {
        FakeTransport tx = new FakeTransport();
        GmsM403Runtime.transport = tx;
        GmsM403Flags.contentEnabled = true;
        GmsPackageTrust.allowProvider = true;

        // 1. Same-authority acquire reuses live lease and ref-counts stable + unstable.
        GmsProviderDirectory.map.put("auth.gms", makeResolved("auth.gms", "com.google.android.gms", 20010053, 10L));
        ContentProviderHolder h1 = GmsProviderRuntime.acquire("auth.gms", true);
        ContentProviderHolder h2 = GmsProviderRuntime.acquire("auth.gms", false);
        check(h1 != null && h2 != null, "both acquires succeed");
        check(tx.opens == 1, "second acquire reused live D2 lease (opens=" + tx.opens + ")");
        check(h1.connection == h2.connection, "reused holder shares connection token");
        check(GmsProviderRuntime.remove(h2.connection, false), "remove unstable");
        check(tx.bindings.get(0).closes == 0, "lease stays alive while stable ref remains");
        check(GmsProviderRuntime.remove(h1.connection, true), "remove final stable");
        check(tx.bindings.get(0).closes == 1, "lease closed on zero refs");

        // 2. After remove(), byAuthority must be cleared (also verifies cleanup mutation).
        // Verify: if remove() did not clear byAuthority, a retiring entry or stale slot could leak.
        ContentProviderHolder h3 = GmsProviderRuntime.acquire("auth.gms", true);
        check(h3 != null && tx.opens == 2 && h3.connection != h1.connection, "fresh lease opened after retirement");

        // Verify byAuthority is actually cleared on remove even when refcount drops to 0.
        try {
            var f = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            f.setAccessible(true);
            var map = (java.util.Map<?, ?>) f.get(null);
            check(map.containsKey("auth.gms"), "live authority tracked in byAuthority");
            GmsProviderRuntime.remove(h3.connection, true);
            check(!map.containsKey("auth.gms"), "remove() cleared byAuthority slot");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }

        // 3. Distinct authorities stay isolated.
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gms", 20010053, 10L));
        ContentProviderHolder ha = GmsProviderRuntime.acquire("auth.gms", true);
        ContentProviderHolder hb = GmsProviderRuntime.acquire("auth.other", true);
        check(tx.opens == 4 && ha.connection != hb.connection, "distinct authorities open distinct leases");
        GmsProviderRuntime.remove(ha.connection, true);
        check(tx.bindings.get(2).closes == 1 && tx.bindings.get(3).closes == 0, "closing auth.gms preserves auth.other");

        // 4. Installation generation drift evicts cached lease instead of reusing old generation.
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gms", 20010053, 20L));
        ContentProviderHolder hb2 = GmsProviderRuntime.acquire("auth.other", true);
        check(tx.bindings.get(3).closes == 1, "old-generation lease evicted and closed");
        check(tx.opens == 5 && hb2.connection != hb.connection, "new-generation lease opened");

        // 5. Dead binding (IOException) evicts stale lease and opens a fresh one.
        tx.bindings.get(4).alive = false;
        ContentProviderHolder hb3 = GmsProviderRuntime.acquire("auth.other", true);
        check(tx.bindings.get(4).closes >= 1 && tx.opens == 6 && hb3.connection != hb2.connection,
                "dead lease evicted and replaced");
        check(GmsProviderRuntime.ref(hb2.connection, -1, 1) && GmsProviderRuntime.remove(hb2.connection, false),
                "5 dead lease holder still releases cleanly after replacement");

        // 6. Explicit died(token) clears byAuthority and closes lease.
        check(GmsProviderRuntime.died(hb3.connection), "died() returns true for live token");
        check(tx.bindings.get(5).closes >= 1, "died() closed lease");
        try {
            var f = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            f.setAccessible(true);
            var map = (java.util.Map<?, ?>) f.get(null);
            check(!map.containsKey("auth.other"), "died() cleared byAuthority slot");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }

        // 6b. Dead binding whose Lease.handle() internal close() ALSO fails must NOT be double-closed in the same acquire().
        ContentProviderHolder hbDead = GmsProviderRuntime.acquire("auth.other", true);
        var bDead = tx.bindings.get(tx.bindings.size() - 1);
        bDead.alive = false;
        bDead.failClose = true;
        boolean deadCloseErr = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true);
        } catch (IllegalStateException expected) {
            deadCloseErr = true;
        }
        check(deadCloseErr && bDead.closes == 1,
                "5b reuse handle()+close() failure did NOT double-close binding");
        bDead.failClose = false;
        check(GmsProviderRuntime.died(hbDead.connection), "5b retiring dead token still closes cleanly on explicit died()");

        // 7. Mid-reuse content flag revocation rejects new reuse WITHOUT destroying caller 1's already-issued lease.
        ContentProviderHolder hc = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeRevoke = tx.opens;
        var hcBinding = tx.bindings.get(tx.bindings.size() - 1);
        hcBinding.onHandle = () -> GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "mid-reuse content=OFF revocation rejects reuse");
        check(tx.opens == opensBeforeRevoke, "revocation did not open another lease");
        check(hcBinding.alive && hcBinding.closes == 0, "mid-reuse OFF did NOT kill caller 1's already-issued lease");
        check(GmsProviderRuntime.remove(hc.connection, true), "caller 1 lease still releases cleanly after mid-reuse OFF");
        check(!hcBinding.alive && hcBinding.closes == 1, "caller 1 clean release closed lease once");
        GmsM403Flags.contentEnabled = true;
        hcBinding.onHandle = null;

        // 7b. Mid-reuse ON->OFF flipping right before catalogue.isCurrent() inside Lease.handle()
        // must STILL reject caller 2 WITHOUT destroying caller 1's already-issued lease.
        ContentProviderHolder hcEarly = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeEarlyRevoke = tx.opens;
        var hcEarlyBinding = tx.bindings.get(tx.bindings.size() - 1);
        hcEarlyBinding.onIsAlive = () -> {
            hcEarlyBinding.onIsAlive = null;
            GmsM403Flags.contentEnabled = false;
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "mid-reuse isAlive->isCurrent OFF rejects reuse");
        check(tx.opens == opensBeforeEarlyRevoke, "early mid-reuse OFF opened zero leases");
        check(hcEarlyBinding.alive && hcEarlyBinding.closes == 0,
                "mid-reuse isAlive->isCurrent OFF did NOT kill caller 1's already-issued lease");
        check(GmsProviderRuntime.remove(hcEarly.connection, true),
                "caller 1 lease still releases cleanly after early mid-reuse OFF");
        check(!hcEarlyBinding.alive && hcEarlyBinding.closes == 1, "caller 1 early-OFF release closed lease once");
        GmsM403Flags.contentEnabled = true;

        // 7c. Codex A1: When content is the SOLE enabled M4-03 flag (otherM403Enabled=false), flipping content OFF
        // right before catalogue.isCurrent() inside Lease.handle() MUST NOT cause session.requireCurrent() to throw
        // M4-03 disabled inside Lease.handle() and destroy caller 1's already-issued live lease.
        GmsM403Runtime.otherM403Enabled = false;
        ContentProviderHolder hcSole = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeSole = tx.opens;
        var hcSoleBinding = tx.bindings.get(tx.bindings.size() - 1);
        hcSoleBinding.onIsAlive = () -> {
            hcSoleBinding.onIsAlive = null;
            GmsM403Flags.contentEnabled = false;
        };
        Throwable soleErr = null;
        try {
            GmsProviderRuntime.acquire("auth.other", false);
        } catch (Throwable err) {
            soleErr = err;
        }
        check(hcSoleBinding.alive && hcSoleBinding.closes == 0,
                "7c sole-flag content=OFF before isCurrent did NOT kill caller 1's live lease");
        check(soleErr instanceof SecurityException,
                "7c sole-flag content=OFF before isCurrent rejects reuse");
        check(tx.opens == opensBeforeSole, "7c sole-flag OFF opened zero leases");
        check(GmsProviderRuntime.ref(hcSole.connection, -1, 1),
                "7c caller 1 release conversion still works after sole-flag OFF reuse rejection");
        check(GmsProviderRuntime.remove(hcSole.connection, false),
                "7c caller 1 final release cleanly closes live lease");
        check(!hcSoleBinding.alive && hcSoleBinding.closes == 1, "7c caller 1 release closed lease once");
        GmsM403Flags.contentEnabled = true;
        GmsM403Runtime.otherM403Enabled = true;

        // 7d. Pre-commit OFF flip (after handle() and requireAuthorityOwnerCurrent(), right before commit lock)
        // rejects reuse WITHOUT destroying caller 1's already-issued live lease.
        ContentProviderHolder hcPreCommit = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforePreCommit = tx.opens;
        var hcPreCommitBinding = tx.bindings.get(tx.bindings.size() - 1);
        final int[] pcContentChecks = {0};
        GmsM403Flags.onContentCheck = () -> {
            if (++pcContentChecks[0] == 5) {
                GmsM403Flags.onContentCheck = null;
                GmsM403Flags.contentEnabled = false;
            }
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "7d pre-commit content=OFF revocation rejects reuse");
        GmsM403Flags.onContentCheck = null;
        check(tx.opens == opensBeforePreCommit, "7d pre-commit OFF opened zero leases");
        check(hcPreCommitBinding.alive && hcPreCommitBinding.closes == 0,
                "7d pre-commit OFF did NOT kill caller 1's already-issued lease");
        check(GmsProviderRuntime.remove(hcPreCommit.connection, true), "7d caller 1 lease still releases cleanly");
        check(!hcPreCommitBinding.alive && hcPreCommitBinding.closes == 1, "7d caller 1 release closed lease once");
        GmsM403Flags.contentEnabled = true;

        // 8. Cross-UID permission and trust gates still run BEFORE reuse on a LIVE cached lease, and evict it on denial.
        ContentProviderHolder hcLive = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeGate = tx.opens;
        var hcBinding1 = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.map.get("auth.other").info.readPermission = "android.permission.PROTECTED";
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "protected readPermission rejects even with live cached lease");
        check(tx.opens == opensBeforeGate && hcBinding1.closes >= 1,
                "protected readPermission opened zero leases and evicted cached lease");
        GmsProviderDirectory.map.get("auth.other").info.readPermission = null;

        ContentProviderHolder hcLive2 = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeTrust = tx.opens;
        var hcBinding2 = tx.bindings.get(tx.bindings.size() - 1);
        GmsPackageTrust.allowProvider = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "untrusted cross-UID caller rejects even with live cached lease");
        check(tx.opens == opensBeforeTrust && hcBinding2.closes >= 1,
                "untrusted cross-UID opened zero leases and evicted cached lease");
        GmsPackageTrust.allowProvider = true;

        // 9. Mid-reuse IllegalStateException (unverified BMS) evicts lease and respects ordinaryAcquisition().
        ContentProviderHolder hd = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeIse = tx.opens;
        tx.bindings.get(tx.bindings.size() - 1).onHandle = () -> { throw new IllegalStateException("bms unverified"); };
        GmsProviderDirectory.ordinary = false;
        boolean caughtIse = false;
        try {
            GmsProviderRuntime.acquire("auth.other", false);
        } catch (IllegalStateException expected) {
            caughtIse = true;
        }
        check(caughtIse && tx.opens == opensBeforeIse && tx.bindings.get(tx.bindings.size() - 1).closes >= 1,
                "privileged mid-reuse IllegalStateException rethrows and evicts lease");
        check(GmsProviderRuntime.ref(hd.connection, -1, 1) && GmsProviderRuntime.remove(hd.connection, false),
                "9 caller 1 release conversion preserved after reuse handle ISE");
        ContentProviderHolder he = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeOrd = tx.opens;
        tx.bindings.get(tx.bindings.size() - 1).onHandle = () -> { throw new IllegalStateException("bms unverified"); };
        GmsProviderDirectory.ordinary = true;
        ContentProviderHolder ordRes = GmsProviderRuntime.acquire("auth.other", false);
        check(ordRes == null && tx.opens == opensBeforeOrd && tx.bindings.get(tx.bindings.size() - 1).closes >= 1,
                "ordinary mid-reuse IllegalStateException returns null and evicts lease");
        check(GmsProviderRuntime.ref(he.connection, -1, 1) && GmsProviderRuntime.remove(he.connection, false),
                "9 ordinary caller 1 release conversion preserved after reuse handle ISE");
        GmsProviderDirectory.ordinary = false;

        // 10. Mid-reuse revocation during handle(): session retirement, provider disable, and cross-UID trust loss.
        ContentProviderHolder hf = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeRetire = tx.opens;
        tx.bindings.get(tx.bindings.size() - 1).onHandle = () -> GmsM403Runtime.sessionCurrent = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "session retirement during handle() rejects reuse");
        check(tx.opens == opensBeforeRetire && tx.bindings.get(tx.bindings.size() - 1).closes >= 1,
                "session retirement evicted lease without reopening");
        GmsM403Runtime.sessionCurrent = true;

        ContentProviderHolder hg = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeDisable = tx.opens;
        tx.bindings.get(tx.bindings.size() - 1).onHandle = () -> GmsProviderDirectory.map.get("auth.other").enabled = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "provider disabled during handle() rejects reuse");
        check(tx.opens == opensBeforeDisable && tx.bindings.get(tx.bindings.size() - 1).closes >= 1,
                "provider disable during handle() evicted lease without reopening");
        GmsProviderDirectory.map.get("auth.other").enabled = true;

        ContentProviderHolder hh = GmsProviderRuntime.acquire("auth.other", true);
        int opensBeforeMidTrust = tx.opens;
        tx.bindings.get(tx.bindings.size() - 1).onHandle = () -> GmsPackageTrust.allowProvider = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", false),
                "cross-UID trust revoked during handle() rejects reuse");
        check(tx.opens == opensBeforeMidTrust && tx.bindings.get(tx.bindings.size() - 1).closes >= 1,
                "cross-UID trust revocation during handle() evicted lease without reopening");
        GmsPackageTrust.allowProvider = true;

        // 11. Per-authority single-flight cold acquire (3 concurrent callers): strictly 1 transport.open(), all converge on 1 live lease.
        final var sfEntered = new java.util.concurrent.CountDownLatch(1);
        final var sfRelease = new java.util.concurrent.CountDownLatch(1);
        final var sfWaitersReady = new java.util.concurrent.CountDownLatch(2);
        final Thread[] sfFirstRef = new Thread[1];
        final boolean[] sfDupOpen = {false};
        int opensBefore11 = tx.opens;
        int beforeMultiRaceIdx = tx.bindings.size();
        tx.onOpen = () -> {
            if (Thread.currentThread() == sfFirstRef[0]) {
                sfEntered.countDown();
                try { sfRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else {
                sfDupOpen[0] = true;
            }
        };
        final ContentProviderHolder[] sfHolders = new ContentProviderHolder[3];
        final Throwable[] sfErrs = new Throwable[3];
        Thread sfFirst = new Thread(() -> {
            try { sfHolders[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { sfErrs[0] = e; }
        });
        sfFirstRef[0] = sfFirst;
        sfFirst.setDaemon(true);
        sfFirst.start();
        check(sfEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "11 first cold caller entered open");
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() != sfFirstRef[0]) sfWaitersReady.countDown();
        };
        Thread sfWaiter1 = new Thread(() -> {
            try { sfHolders[1] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { sfErrs[1] = e; }
        });
        Thread sfWaiter2 = new Thread(() -> {
            try { sfHolders[2] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { sfErrs[2] = e; }
        });
        sfWaiter1.setDaemon(true);
        sfWaiter2.setDaemon(true);
        sfWaiter1.start();
        sfWaiter2.start();
        check(sfWaitersReady.await(3, java.util.concurrent.TimeUnit.SECONDS), "11 concurrent waiters passed precheck");
        long sfWaitDeadline = System.nanoTime() + 2_000_000_000L;
        while (!sfDupOpen[0] && System.nanoTime() < sfWaitDeadline
                && (sfWaiter1.getState() != Thread.State.WAITING || sfWaiter2.getState() != Thread.State.WAITING)) {
            Thread.yield();
        }
        GmsProviderDirectory.onAfterRequireEnabled = null;
        sfRelease.countDown();
        sfFirst.join(3000);
        sfWaiter1.join(3000);
        sfWaiter2.join(3000);
        tx.onOpen = null;
        check(!sfDupOpen[0] && tx.opens == opensBefore11 + 1,
                "11 single-flight opened strictly 1 binding across 3 concurrent cold callers");
        check(sfErrs[0] == null && sfErrs[1] == null && sfErrs[2] == null, "11 all 3 concurrent cold callers succeeded");
        check(sfHolders[0] != null && sfHolders[1] != null && sfHolders[2] != null
                && sfHolders[0].connection == sfHolders[1].connection
                && sfHolders[0].connection == sfHolders[2].connection,
                "11 all 3 concurrent cold callers converged on single live connection");
        try {
            var fc = GmsProviderRuntime.class.getDeclaredField("connections");
            fc.setAccessible(true);
            var cmap = (java.util.Map<?, ?>) fc.get(null);
            check(cmap.size() == 1, "11 connections holds exactly 1 deduplicated lease");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        int stillAliveInMulti = 0;
        for (int i = beforeMultiRaceIdx; i < tx.bindings.size(); i++) {
            if (tx.bindings.get(i).alive) stillAliveInMulti++;
        }
        check(stillAliveInMulti == 1, "11 exactly 1 binding alive");
        check(GmsProviderRuntime.remove(sfHolders[0].connection, true), "11 release 1/3");
        check(GmsProviderRuntime.remove(sfHolders[1].connection, true), "11 release 2/3");
        check(GmsProviderRuntime.remove(sfHolders[2].connection, true), "11 release 3/3");

        // 12. Cold-open failure + close() failure retains cleanup ownership in pendingCloses AND blocks
        // concurrent single-flight waiter from opening a second live binding (Codex A1).
        final var failEntered = new java.util.concurrent.CountDownLatch(1);
        final var failRelease = new java.util.concurrent.CountDownLatch(1);
        final var failWaiterReady = new java.util.concurrent.CountDownLatch(1);
        final Thread[] failFirstRef = new Thread[1];
        final FakeBinding[] failLoserBinding = new FakeBinding[1];
        int opensBefore12 = tx.opens;
        tx.onCreated = b -> {
            if (Thread.currentThread() == failFirstRef[0]) {
                b.failClose = true;
                failLoserBinding[0] = b;
                final int[] hCalls = {0};
                b.onHandle = () -> {
                    if (++hCalls[0] == 2) {
                        b.onHandle = null;
                        failEntered.countDown();
                        try { failRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                        catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                        throw new IllegalStateException("cold-open validation failed");
                    }
                };
            }
        };
        final Throwable[] failFirstErr = new Throwable[1];
        Thread failFirst = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { failFirstErr[0] = e; }
        });
        failFirstRef[0] = failFirst;
        failFirst.setDaemon(true);
        failFirst.start();
        check(failEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "12 failFirst opened binding and paused");
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() != failFirstRef[0]) failWaiterReady.countDown();
        };
        final Throwable[] failWaiterErr = new Throwable[1];
        Thread failWaiter = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { failWaiterErr[0] = e; }
        });
        failWaiter.setDaemon(true);
        failWaiter.start();
        check(failWaiterReady.await(3, java.util.concurrent.TimeUnit.SECONDS), "12 concurrent waiter passed precheck");
        long fwDeadline = System.nanoTime() + 2_000_000_000L;
        while (System.nanoTime() < fwDeadline && failWaiter.getState() != Thread.State.WAITING) {
            Thread.yield();
        }
        GmsProviderDirectory.onAfterRequireEnabled = null;
        failRelease.countDown();
        failFirst.join(3000);
        failWaiter.join(3000);
        tx.onCreated = null;
        check(failFirstErr[0] instanceof IllegalStateException, "12 cold-open failure propagated IllegalStateException");
        check(failWaiterErr[0] instanceof IllegalStateException, "12 concurrent waiter blocked by pendingCloses");
        check(tx.opens == opensBefore12 + 1, "12 concurrent waiter opened ZERO second live binding while close failed");
        check(failLoserBinding[0] != null && failLoserBinding[0].alive, "12 failed binding is still alive before retry");
        try {
            var fp = GmsProviderRuntime.class.getDeclaredField("pendingCloseCount");
            fp.setAccessible(true);
            check(fp.getInt(null) == 1, "12 failed cold-open lease retained in pendingCloses (not orphaned)");
            // 12b. T1 single-retry fail-closed on pendingCloses (using distinct String instance to test .equals(), not ==):
            int closesBeforePendingBlock = failLoserBinding[0].closes;
            int opensBeforePendingBlock = tx.opens;
            boolean blockedByPending = false;
            try {
                GmsProviderRuntime.acquire(new String("auth.other"), true);
            } catch (IllegalStateException expected) {
                blockedByPending = true;
            }
            check(blockedByPending && tx.opens == opensBeforePendingBlock,
                    "12b T1 blocked new cold open while pending close still failing");
            check(failLoserBinding[0].closes == closesBeforePendingBlock + 1,
                    "12b T1 retried pending close strictly once (no loop)");

            // 12c. 128 connection limit INCLUDES pendingCloses (127 active + 1 pending = 128 -> 128th rejects).
            List<ContentProviderHolder> capHolders = new ArrayList<>();
            for (int i = 0; i < 127; i++) {
                String ca = "auth.cap." + i;
                GmsProviderDirectory.map.put(ca, makeResolved(ca, "com.google.android.gsf", 20010053, 250L));
                capHolders.add(GmsProviderRuntime.acquire(ca, true));
            }
            String capOverflow = "auth.cap.127";
            GmsProviderDirectory.map.put(capOverflow, makeResolved(capOverflow, "com.google.android.gsf", 20010053, 250L));
            int opensBeforeCap = tx.opens;
            boolean capRejected = false;
            try {
                GmsProviderRuntime.acquire(capOverflow, true);
            } catch (IllegalStateException expected) {
                capRejected = expected.getMessage() != null && expected.getMessage().contains("Provider connection limit");
            }
            check(capRejected, "12c 128 connection limit counts pendingCloses (127 active + 1 pending rejects next)");
            check(tx.opens == opensBeforeCap, "12c 128 cap rejected before opening transport");

            // 12d. Concurrent cold open reservation: release 1 cap holder (126 active + 1 pending = 127),
            // pause 1 cold open inside tx.onOpen (reserving slot 128); 2nd concurrent cold open MUST reject before open!
            check(GmsProviderRuntime.remove(capHolders.remove(capHolders.size() - 1).connection, true), "12d free 1 slot to 127");
            final var capPause = new java.util.concurrent.CountDownLatch(1);
            final var capResume = new java.util.concurrent.CountDownLatch(1);
            final Thread[] capFirstRef = new Thread[1];
            tx.onOpen = () -> {
                if (Thread.currentThread() == capFirstRef[0]) {
                    capPause.countDown();
                    try { capResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                }
            };
            final ContentProviderHolder[] capFirstHolder = new ContentProviderHolder[1];
            final Throwable[] capFirstErr = new Throwable[1];
            Thread capFirst = new Thread(() -> {
                try { capFirstHolder[0] = GmsProviderRuntime.acquire("auth.cap.126", true); }
                catch (Throwable e) { capFirstErr[0] = e; }
            });
            capFirstRef[0] = capFirst;
            capFirst.setDaemon(true);
            capFirst.start();
            check(capPause.await(3, java.util.concurrent.TimeUnit.SECONDS), "12d first cold open reserved slot 128");
            int opensBeforeConcurrentCap = tx.opens;
            boolean concurrentCapRejected = false;
            try {
                GmsProviderRuntime.acquire(capOverflow, true);
            } catch (IllegalStateException expected) {
                concurrentCapRejected = expected.getMessage() != null && expected.getMessage().contains("Provider connection limit");
            }
            capResume.countDown();
            capFirst.join(3000);
            tx.onOpen = null;
            check(concurrentCapRejected && tx.opens == opensBeforeConcurrentCap + 1,
                    "12d concurrent cold open at 127+1 rejected before opening");
            check(capFirstErr[0] == null && capFirstHolder[0] != null, "12d first cold open succeeded into slot 128");
            check(GmsProviderRuntime.remove(capFirstHolder[0].connection, true), "12d release capFirstHolder");

            for (ContentProviderHolder ch : capHolders) {
                check(GmsProviderRuntime.remove(ch.connection, true), "12c release cap holder");
            }
            for (int i = 0; i <= 127; i++) GmsProviderDirectory.map.remove("auth.cap." + i);

            // Retry succeeds once close() stops failing, triggered automatically by next acquire().
            failLoserBinding[0].failClose = false;
            ContentProviderHolder wAfterPending = GmsProviderRuntime.acquire("auth.other", true);
            check(wAfterPending != null && !failLoserBinding[0].alive,
                    "pendingCloses retry closed the previously failed loser binding");
            check(fp.getInt(null) == 0, "pendingCloses drained cleanly after successful retry");
            check(GmsProviderRuntime.remove(wAfterPending.connection, true), "release wAfterPending");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }

        // 13a2. Pre-commit recheck: gen1 pauses right after handle() returns; directory switches to gen2b WITHOUT gen2b registering;
        // gen1 resumes and pre-commit resolved.requireEnabledCurrent() rejects before entering synchronized(connections).
        final var preCommitPause = new java.util.concurrent.CountDownLatch(1);
        final var preCommitResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] preCommitRef = new Thread[1];
        tx.onCreated = b -> {
            if (Thread.currentThread() == preCommitRef[0]) {
                final int[] hCalls = {0};
                b.onHandle = () -> {
                    if (++hCalls[0] == 2) {
                        b.onHandle = null;
                        preCommitPause.countDown();
                        try { preCommitResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                        catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                    }
                };
            }
        };
        final Throwable[] preCommitErr = new Throwable[1];
        final ContentProviderHolder[] preCommitHolder = new ContentProviderHolder[1];
        Thread preCommitThread = new Thread(() -> {
            try { preCommitHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { preCommitErr[0] = e; }
        });
        preCommitRef[0] = preCommitThread;
        preCommitThread.setDaemon(true);
        preCommitThread.start();
        check(preCommitPause.await(3, java.util.concurrent.TimeUnit.SECONDS), "13a2 gen1 paused after handle()");
        tx.onCreated = null;
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 280L));
        preCommitResume.countDown();
        preCommitThread.join(3000);
        check(preCommitHolder[0] == null && preCommitErr[0] instanceof SecurityException,
                "13a2 pre-commit recheck rejected stale gen1 after directory switch even with empty slot");

        // 13a. Race A (incumbent in slot): gen1 pauses right before Lock 1 via onAfterRequireEnabled;
        // gen2 acquires and stays in byAuthority; gen1 resumes, sees gen2 incumbent, and fails closed without touching gen2.
        final var gen1BeforeLock = new java.util.concurrent.CountDownLatch(1);
        final var gen1Resume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] gen1ThreadRef = new Thread[1];
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() == gen1ThreadRef[0]) {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                gen1BeforeLock.countDown();
                try { gen1Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] gen1Err = new Throwable[1];
        Thread gen1Thread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { gen1Err[0] = e; }
        });
        gen1ThreadRef[0] = gen1Thread;
        gen1Thread.setDaemon(true);
        gen1Thread.start();
        check(gen1BeforeLock.await(3, java.util.concurrent.TimeUnit.SECONDS), "13a gen1 paused before Lock 1");
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 300L));
        ContentProviderHolder wGen2 = GmsProviderRuntime.acquire("auth.other", true);
        check(wGen2 != null, "13a gen2 acquired winner");
        gen1Resume.countDown();
        gen1Thread.join(3000);
        check(gen1Err[0] instanceof SecurityException, "13a stale gen1 rejected after seeing gen2 incumbent");
        int opensBeforeGen2Reuse = tx.opens;
        ContentProviderHolder wGen2Again = GmsProviderRuntime.acquire("auth.other", true);
        check(wGen2Again != null && wGen2Again.connection == wGen2.connection && tx.opens == opensBeforeGen2Reuse,
                "13a next gen2 acquire reused wGen2 (zero duplicate same-gen connections)");
        check(GmsProviderRuntime.remove(wGen2Again.connection, true), "release wGen2Again");
        check(GmsProviderRuntime.remove(wGen2.connection, true), "release wGen2");

        // 13b. Race B (ABA empty-slot): gen1 pauses before Lock 1 via onAfterRequireEnabled;
        // gen3 acquires AND releases (emptying byAuthority); gen1 resumes and MUST NOT commit into empty slot.
        final var emptyPause = new java.util.concurrent.CountDownLatch(1);
        final var emptyResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] emptyGen1Ref = new Thread[1];
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() == emptyGen1Ref[0]) {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                emptyPause.countDown();
                try { emptyResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] emptyErr = new Throwable[1];
        final ContentProviderHolder[] emptyHolder = new ContentProviderHolder[1];
        Thread emptyGen1 = new Thread(() -> {
            try { emptyHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { emptyErr[0] = e; }
        });
        emptyGen1Ref[0] = emptyGen1;
        emptyGen1.setDaemon(true);
        emptyGen1.start();
        check(emptyPause.await(3, java.util.concurrent.TimeUnit.SECONDS), "13b gen1 paused before Lock 1");
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 400L));
        ContentProviderHolder wGen3 = GmsProviderRuntime.acquire("auth.other", true);
        check(wGen3 != null && GmsProviderRuntime.remove(wGen3.connection, true), "13b gen3 acquired and released (emptying byAuthority)");
        emptyResume.countDown();
        emptyGen1.join(3000);
        check(emptyHolder[0] == null && emptyErr[0] instanceof SecurityException,
                "13b stale gen1 rejected even when byAuthority emptied before commit");

        // 13c. Cross-generation precheck-pause race: stale caller pauses after precheck, newer gen registers;
        // stale caller resuming MUST NOT died() the newer incumbent.
        var staleResolved = makeResolved("auth.other", "com.google.android.gsf", 20010053, 400L);
        GmsProviderDirectory.map.put("auth.other", staleResolved);
        final var prePause = new java.util.concurrent.CountDownLatch(1);
        final var preResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] preThreadRef = new Thread[1];
        GmsProviderDirectory.onRequireEnabled = () -> {
            if (Thread.currentThread() == preThreadRef[0]) {
                GmsProviderDirectory.onRequireEnabled = null;
                prePause.countDown();
                try { preResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] preErr = new Throwable[1];
        Thread preThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true, staleResolved); }
            catch (Throwable e) { preErr[0] = e; }
        });
        preThreadRef[0] = preThread;
        preThread.setDaemon(true);
        preThread.start();
        check(prePause.await(3, java.util.concurrent.TimeUnit.SECONDS), "13c stale caller paused at precheck");
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 500L));
        ContentProviderHolder wGen4 = GmsProviderRuntime.acquire("auth.other", true);
        var bGen4 = tx.bindings.get(tx.bindings.size() - 1);
        int opensAfterGen4 = tx.opens;
        preResume.countDown();
        preThread.join(3000);
        check(preErr[0] instanceof SecurityException, "13c stale caller rejected");
        check(bGen4.alive && bGen4.closes == 0, "13c stale caller did NOT kill newer gen4 incumbent");
        ContentProviderHolder wGen4Reuse = GmsProviderRuntime.acquire("auth.other", true);
        check(wGen4Reuse != null && wGen4Reuse.connection == wGen4.connection && tx.opens == opensAfterGen4,
                "13c gen4 incumbent still reused with zero extra opens");
        check(GmsProviderRuntime.remove(wGen4Reuse.connection, true), "release wGen4Reuse");
        check(GmsProviderRuntime.remove(wGen4.connection, true), "release wGen4");

        // 13d. Cross-generation post-precheck pause: stale caller PASSES precheck, then pauses before reading byAuthority;
        // newer gen5 registers; stale caller resumes, sees identity mismatch, MUST recheck before died() so gen5 stays alive.
        var staleResolved2 = makeResolved("auth.other", "com.google.android.gsf", 20010053, 500L);
        GmsProviderDirectory.map.put("auth.other", staleResolved2);
        final var postPrePause = new java.util.concurrent.CountDownLatch(1);
        final var postPreResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] postPreThreadRef = new Thread[1];
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() == postPreThreadRef[0]) {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                postPrePause.countDown();
                try { postPreResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] postPreErr = new Throwable[1];
        Thread postPreThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true, staleResolved2); }
            catch (Throwable e) { postPreErr[0] = e; }
        });
        postPreThreadRef[0] = postPreThread;
        postPreThread.setDaemon(true);
        postPreThread.start();
        check(postPrePause.await(3, java.util.concurrent.TimeUnit.SECONDS), "13d stale caller paused after precheck");
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 600L));
        ContentProviderHolder wGen5 = GmsProviderRuntime.acquire("auth.other", true);
        var bGen5 = tx.bindings.get(tx.bindings.size() - 1);
        int opensAfterGen5 = tx.opens;
        postPreResume.countDown();
        postPreThread.join(3000);
        check(postPreErr[0] instanceof SecurityException, "13d stale caller rejected at identity-mismatch recheck");
        check(bGen5.alive && bGen5.closes == 0, "13d stale caller did NOT kill newer gen5 incumbent");
        ContentProviderHolder wGen5Reuse = GmsProviderRuntime.acquire("auth.other", true);
        check(wGen5Reuse != null && wGen5Reuse.connection == wGen5.connection && tx.opens == opensAfterGen5,
                "13d gen5 incumbent still reused with zero extra opens");
        check(GmsProviderRuntime.remove(wGen5Reuse.connection, true), "release wGen5Reuse");
        check(GmsProviderRuntime.remove(wGen5.connection, true), "release wGen5");

        // 13e. Cross-package authority collision appearing during same-identity reuse (A3):
        // pkgA stays installed & enabled (so resolved.requireEnabledCurrent() passes), while pkgB also
        // enables auth.other causing GmsProviderDirectory.resolve("auth.other") to throw authority collision.
        ContentProviderHolder hColl = GmsProviderRuntime.acquire("auth.other", true);
        var bColl = tx.bindings.get(tx.bindings.size() - 1);
        bColl.onHandle = () -> {
            bColl.onHandle = null;
            GmsProviderDirectory.collisionAuthorities.add("auth.other");
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "13e cross-package authority collision during same-identity reuse rejected");
        GmsProviderDirectory.collisionAuthorities.remove("auth.other");
        check(bColl.alive && bColl.closes == 0, "13e collision rejected caller 2 without evicting caller 1's live lease");
        check(GmsProviderRuntime.remove(hColl.connection, true), "13e release hColl");

        // 13e3. Codex A4: Independent negative control for resolved.requireEnabledCurrent() in reuse commit:
        // disabledOwners is set inside bDis.onHandle (runs identically in BOTH original and mutant!).
        // Catalogue resolve() still returns the entry; only requireEnabledCurrent() catches runtime disable.
        ContentProviderHolder hDis = GmsProviderRuntime.acquire("auth.other", true);
        var bDis = tx.bindings.get(tx.bindings.size() - 1);
        bDis.onHandle = () -> {
            bDis.onHandle = null;
            GmsProviderDirectory.disabledOwners.add("auth.other");
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "13e3 owner disabled during handle() rejected independently by requireEnabledCurrent");
        GmsProviderDirectory.disabledOwners.remove("auth.other");
        check(!bDis.alive && bDis.closes == 1, "13e3 disabled owner evicted cached lease");
        check(!GmsProviderRuntime.remove(hDis.connection, true), "13e3 evicted token already removed");

        // 13e2. Cross-package authority collision appearing AFTER resolved.requireEnabledCurrent() and
        // BEFORE GmsProviderDirectory.resolve() in reuse path (Codex A2): resolve() runs LAST and catches it.
        ContentProviderHolder hColl2 = GmsProviderRuntime.acquire("auth.other", true);
        var bColl2 = tx.bindings.get(tx.bindings.size() - 1);
        bColl2.onHandle = () -> {
            bColl2.onHandle = null;
            GmsProviderDirectory.onAfterRequireEnabled = () -> {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                GmsProviderDirectory.collisionAuthorities.add("auth.other");
            };
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "13e2 collision between requireEnabledCurrent and resolve rejected");
        GmsProviderDirectory.collisionAuthorities.remove("auth.other");
        check(bColl2.alive && bColl2.closes == 0, "13e2 collision rejected caller 2 without evicting caller 1's live lease");
        check(GmsProviderRuntime.remove(hColl2.connection, true), "13e2 release hColl2");

        // 13f. Per-authority single-flight concurrency (Codex B2 + GLM A-2 + R4 #3): unrelated authority churn —
        // including colliding-hash pair com.google.provider.9 vs com.google.provider.62 — runs in full parallel
        // and NEVER aborts or yields com.google.provider.62's cold-start. Proven deterministically via untimed
        // churnResume.await() (so .62 CANNOT time out and release its slot early) + AtomicBoolean churnInHandle +
        // p9Opened/p9Done latches + WAITING-on-Object.wait detection (zero timing/timeout-decided assertions).
        GmsProviderDirectory.map.put("com.google.provider.62", makeResolved("com.google.provider.62", "com.google.android.gsf", 20010053, 600L));
        GmsProviderDirectory.map.put("com.google.provider.9", makeResolved("com.google.provider.9", "com.google.android.gsf", 20010053, 600L));
        final var churnPaused = new java.util.concurrent.CountDownLatch(1);
        final var churnResume = new java.util.concurrent.CountDownLatch(1);
        final var churnInHandle = new java.util.concurrent.atomic.AtomicBoolean(false);
        final var p9Opened = new java.util.concurrent.CountDownLatch(1);
        final var p9Done = new java.util.concurrent.CountDownLatch(1);
        final var p9OpenedWhile62Held = new java.util.concurrent.atomic.AtomicBoolean(false);
        final var p9DoneWhile62Held = new java.util.concurrent.atomic.AtomicBoolean(false);
        final Thread[] churnOtherRef = new Thread[1];
        final Thread[] p9ThreadRef = new Thread[1];
        int opensBefore13f = tx.opens;
        tx.onCreated = b -> {
            if (Thread.currentThread() == churnOtherRef[0]) {
                b.onHandle = () -> {
                    b.onHandle = null;
                    churnInHandle.set(true);
                    churnPaused.countDown();
                    try { churnResume.await(); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                    finally { churnInHandle.set(false); }
                };
            } else if (Thread.currentThread() == p9ThreadRef[0]) {
                p9OpenedWhile62Held.set(churnInHandle.get());
                p9Opened.countDown();
            }
        };
        final ContentProviderHolder[] churnHolder = new ContentProviderHolder[1];
        final Throwable[] churnErr = new Throwable[1];
        final var churnDone = new java.util.concurrent.CountDownLatch(1);
        Thread churnOther = new Thread(() -> {
            try { churnHolder[0] = GmsProviderRuntime.acquire("com.google.provider.62", true); }
            catch (Throwable e) { churnErr[0] = e; }
            finally { churnDone.countDown(); }
        });
        churnOtherRef[0] = churnOther;
        churnOther.setDaemon(true);
        churnOther.start();
        boolean p9FinishedConcurrently = false;
        Thread p9Thread = null;
        final ContentProviderHolder[] p9Holder = new ContentProviderHolder[1];
        final Throwable[] p9Err = new Throwable[1];
        try {
            churnPaused.await();
            p9Thread = new Thread(() -> {
                try {
                    p9Holder[0] = GmsProviderRuntime.acquire("com.google.provider.9", true);
                    p9DoneWhile62Held.set(churnInHandle.get());
                } catch (Throwable e) {
                    p9Err[0] = e;
                } finally {
                    p9Done.countDown();
                }
            });
            p9ThreadRef[0] = p9Thread;
            p9Thread.setDaemon(true);
            p9Thread.start();
            boolean p9BlockedInWait = false;
            while (p9Done.getCount() > 0 && p9Thread.isAlive()) {
                // p9Opened.getCount() > 0 means p9 has NOT yet reached transport.open(); if WAITING on Object.wait
                // before opening, it is deterministically serialized behind .62's in-flight cold open.
                if (p9Opened.getCount() > 0 && p9Thread.getState() == Thread.State.WAITING) {
                    for (StackTraceElement ste : p9Thread.getStackTrace()) {
                        if ("java.lang.Object".equals(ste.getClassName()) && "wait".equals(ste.getMethodName())) {
                            p9BlockedInWait = true;
                            break;
                        }
                    }
                    if (p9BlockedInWait) break;
                }
                Thread.yield();
            }
            if (!p9BlockedInWait) {
                p9Done.await();
            }
            p9FinishedConcurrently = !p9BlockedInWait && p9Opened.getCount() == 0 && p9Done.getCount() == 0
                    && p9OpenedWhile62Held.get() && p9DoneWhile62Held.get()
                    && p9Err[0] == null && p9Holder[0] != null;
            if (p9FinishedConcurrently) {
                check(GmsProviderRuntime.remove(p9Holder[0].connection, true), "13f release com.google.provider.9");
            }
        } finally {
            churnResume.countDown();
            tx.onCreated = null;
            churnDone.await();
            if (!p9FinishedConcurrently && p9Thread != null) {
                p9Thread.interrupt();
                p9Done.await();
            }
        }
        check(p9FinishedConcurrently,
                "13f unrelated colliding-stripe authority com.google.provider.9 ran concurrently with com.google.provider.62");
        check(churnErr[0] == null && churnHolder[0] != null, "13f com.google.provider.62 committed cleanly");
        check(tx.opens == opensBefore13f + 2,
                "13f unrelated authority churn did NOT abort com.google.provider.62 cold-start");
        check(GmsProviderRuntime.remove(churnHolder[0].connection, true), "13f release churnHolder");
        GmsProviderDirectory.map.remove("com.google.provider.62");
        GmsProviderDirectory.map.remove("com.google.provider.9");

        // 13g. Stale disabled snapshot MUST NOT evict a later re-enabled healthy lease of same installation (Codex A2+A3):
        // covers ordinary=true, ordinary=false, and transient IllegalStateException on directory refresh.
        var staleDisabled = makeResolved("auth.other", "com.google.android.gsf", 20010053, 600L);
        staleDisabled.enabled = false;
        ContentProviderHolder hReenabled = GmsProviderRuntime.acquire("auth.other", true);
        var bReenabled = tx.bindings.get(tx.bindings.size() - 1);
        int opensBefore13g = tx.opens;
        GmsProviderDirectory.ordinary = true;
        check(GmsProviderRuntime.acquire("auth.other", true, staleDisabled) == null,
                "13g ordinary stale disabled returns null");
        GmsProviderDirectory.ordinary = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", true, staleDisabled),
                "13g non-ordinary stale disabled throws SecurityException without evicting");
        GmsProviderDirectory.resolveFailure = new IllegalStateException("transient bms error");
        denied(() -> GmsProviderRuntime.acquire("auth.other", true, staleDisabled),
                "13g non-ordinary stale disabled with transient BMS error throws without evicting");
        GmsProviderDirectory.resolveFailure = null;
        check(bReenabled.alive && bReenabled.closes == 0,
                "13g stale disabled snapshot did NOT evict re-enabled healthy lease");
        ContentProviderHolder hReenabledReuse = GmsProviderRuntime.acquire("auth.other", true);
        check(hReenabledReuse != null && hReenabledReuse.connection == hReenabled.connection && tx.opens == opensBefore13g,
                "13g re-enabled healthy lease still reused with zero extra opens");
        check(GmsProviderRuntime.remove(hReenabledReuse.connection, true), "13g release reuse");
        check(GmsProviderRuntime.remove(hReenabled.connection, true), "13g release hReenabled");

        // 14. Registered remove() close failure retains ownership and prevents duplicate live binding on next acquire().
        ContentProviderHolder hRet = GmsProviderRuntime.acquire("auth.other", true);
        var bRet = tx.bindings.get(tx.bindings.size() - 1);
        bRet.failClose = true;
        boolean remFailCaught = false;
        try {
            GmsProviderRuntime.remove(hRet.connection, true);
        } catch (IllegalStateException expected) {
            remFailCaught = true;
        }
        check(remFailCaught && bRet.alive, "remove() close failure threw and left binding alive in connections");
        int opensWhileRetiringFails = tx.opens;
        int closesBeforeRetRetry = bRet.closes;
        boolean acqBlockedByRetiring = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true);
        } catch (IllegalStateException expected) {
            acqBlockedByRetiring = true;
        }
        check(acqBlockedByRetiring && tx.opens == opensWhileRetiringFails,
                "acquire() refused to open duplicate live binding while retiring close still failing");
        check(bRet.closes == closesBeforeRetRetry + 1,
                "14 T1 retried retiring close strictly once (no loop)");
        bRet.failClose = false;
        ContentProviderHolder afterRetDrain = GmsProviderRuntime.acquire("auth.other", true);
        check(afterRetDrain != null && !bRet.alive && bRet.closes >= 3,
                "next acquire() retried and closed retiring binding before opening replacement");
        check(GmsProviderRuntime.remove(afterRetDrain.connection, true), "release afterRetDrain");

        // 15. ON->OFF transition rejects new acquire WITHOUT killing already-issued lease (preserves main lifecycle).
        ContentProviderHolder hOn = GmsProviderRuntime.acquire("auth.other", true);
        var bOn = tx.bindings.get(tx.bindings.size() - 1);
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", true), "OFF rejects new public acquire");
        denied(() -> GmsProviderRuntime.acquire("auth.other", true, GmsProviderDirectory.map.get("auth.other")),
                "OFF rejects new internal acquire");
        check(bOn.alive && bOn.closes == 0, "ON->OFF did NOT prematurely close already-issued lease");
        check(GmsProviderRuntime.remove(hOn.connection, true), "already-issued token still releases cleanly after OFF");
        check(!bOn.alive && bOn.closes == 1, "clean release after OFF closed lease once");
        GmsM403Flags.contentEnabled = true;

        // 15b. Positive ref(token, +1, 0) under OFF MUST still reject; single-holder (Decision 1a, R10) closes sole binding matching main.
        ContentProviderHolder hOnRef = GmsProviderRuntime.acquire("auth.other", true);
        var bOnRef = tx.bindings.get(tx.bindings.size() - 1);
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hOnRef.connection, 1, 0), "OFF rejects positive ref() matching main");
        check(!bOnRef.alive && bOnRef.closes == 1, "15b single-holder OFF ref(+1,0) closed sole binding matching main");
        GmsProviderRuntime.died(hOnRef.connection);
        check(bOnRef.closes == 1, "15b died() cleaned up closed token with zero double-close");
        GmsM403Flags.contentEnabled = true;

        // 15c. Deterministic A1 interleaving: Thread A finishes existing.lease.handle() and pauses right before
        // reuse commit lock; Thread B runs ref(token, +1, 0) on dead binding which closes it inside Lease.handle()
        // and pauses in onClose BEFORE ref()'s finally clears byAuthority. Thread A resumes while activeHandleChecks==1
        // and MUST NOT commit the closed lease; once Thread B exits, Thread A opens a fresh live lease.
        ContentProviderHolder hDeadRef = GmsProviderRuntime.acquire("auth.other", true);
        var bDeadRef = tx.bindings.get(tx.bindings.size() - 1);
        final var aPausedBeforeCommit = new java.util.concurrent.CountDownLatch(1);
        final var aResumeCommit = new java.util.concurrent.CountDownLatch(1);
        final var bClosedInRef = new java.util.concurrent.CountDownLatch(1);
        final var bReleaseRefClose = new java.util.concurrent.CountDownLatch(1);
        final Thread[] aReuseThreadRef = new Thread[1];
        final int[] aAfterCount = {0};
        final int[] aContentAfterResume = {0};
        bDeadRef.onHandle = () -> {
            if (Thread.currentThread() == aReuseThreadRef[0]) {
                bDeadRef.onHandle = null;
                GmsProviderDirectory.onAfterResolve = () -> {
                    if (Thread.currentThread() == aReuseThreadRef[0] && ++aAfterCount[0] == 1) {
                        GmsProviderDirectory.onAfterResolve = null;
                        aPausedBeforeCommit.countDown();
                        try { aResumeCommit.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                        catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                    }
                };
            }
        };
        final ContentProviderHolder[] aHolder = new ContentProviderHolder[1];
        final Throwable[] aErr = new Throwable[1];
        Thread aReuseThread = new Thread(() -> {
            try {
                aHolder[0] = GmsProviderRuntime.acquire("auth.other", true);
            } catch (Throwable e) {
                aErr[0] = e;
            } finally {
                bReleaseRefClose.countDown();
            }
        });
        aReuseThreadRef[0] = aReuseThread;
        aReuseThread.setDaemon(true);
        aReuseThread.start();
        check(aPausedBeforeCommit.await(3, java.util.concurrent.TimeUnit.SECONDS),
                "15c Thread A paused right before reuse commit lock");
        bDeadRef.alive = false;
        bDeadRef.onClose = () -> {
            bDeadRef.onClose = null;
            bClosedInRef.countDown();
            try { bReleaseRefClose.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final Throwable[] bRefErr = new Throwable[1];
        Thread bRefThread = new Thread(() -> {
            try { GmsProviderRuntime.ref(hDeadRef.connection, 1, 0); }
            catch (Throwable e) { bRefErr[0] = e; }
        });
        bRefThread.setDaemon(true);
        bRefThread.start();
        check(bClosedInRef.await(3, java.util.concurrent.TimeUnit.SECONDS),
                "15c Thread B ref() closed binding inside Lease.handle() before finally");
        // Arm content check hook: fires on 1st call inside commit synchronized(connections) while Thread A
        // HOLDS the connections monitor -> Thread B cannot enter finally until Thread A either calls
        // connections.wait() (fixed) or commits the closed lease immediately (mutated). 100% deterministic!
        GmsM403Flags.onContentCheck = () -> {
            if (Thread.currentThread() == aReuseThreadRef[0] && ++aContentAfterResume[0] == 1) {
                GmsM403Flags.onContentCheck = null;
                bReleaseRefClose.countDown();
            }
        };
        aResumeCommit.countDown();
        aReuseThread.join(3000);
        bRefThread.join(3000);
        GmsM403Flags.onContentCheck = null;
        check(bRefErr[0] instanceof IllegalStateException, "15c ref() threw on dead binding");
        check(aErr[0] == null && aHolder[0] != null, "15c Thread A completed cleanly with fresh lease");
        var bAfterRef = tx.bindings.get(tx.bindings.size() - 1);
        check(aHolder[0].connection != hDeadRef.connection && bAfterRef.alive,
                "15c concurrent ref() prevented reuse from committing closed lease");
        check(GmsProviderRuntime.remove(aHolder[0].connection, true), "15c release fresh lease");
        GmsProviderRuntime.died(hDeadRef.connection);

        // Also check single-threaded ref() failure clears byAuthority immediately.
        ContentProviderHolder hDeadRef2 = GmsProviderRuntime.acquire("auth.other", true);
        var bDeadRef2 = tx.bindings.get(tx.bindings.size() - 1);
        bDeadRef2.alive = false;
        boolean refThrew = false;
        try {
            GmsProviderRuntime.ref(hDeadRef2.connection, 1, 0);
        } catch (IllegalStateException expected) {
            refThrew = true;
        }
        check(refThrew, "15c single-thread ref() threw on dead binding");
        try {
            var fb = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            fb.setAccessible(true);
            var bmap = (java.util.Map<?, ?>) fb.get(null);
            check(!bmap.containsKey("auth.other"), "15c failed ref() removed closed lease from byAuthority");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        GmsProviderRuntime.died(hDeadRef2.connection);

        // 15c2. Codex A2: Reuse waiting on connections.wait() for a concurrent healthy ref() MUST NOT commit
        // using pre-wait directory resolution if a cross-package collision appeared during the wait.
        ContentProviderHolder hWaitColl = GmsProviderRuntime.acquire("auth.other", true);
        var bWaitColl = tx.bindings.get(tx.bindings.size() - 1);
        final var a2Paused = new java.util.concurrent.CountDownLatch(1);
        final var a2Resume = new java.util.concurrent.CountDownLatch(1);
        final var b2InRef = new java.util.concurrent.CountDownLatch(1);
        final var b2Release = new java.util.concurrent.CountDownLatch(1);
        final Thread[] a2ThreadRef = new Thread[1];
        final int[] a2AfterCount = {0};
        final int[] a2ContentCount = {0};
        bWaitColl.onHandle = () -> {
            if (Thread.currentThread() == a2ThreadRef[0]) {
                bWaitColl.onHandle = null;
                GmsProviderDirectory.onAfterResolve = () -> {
                    if (Thread.currentThread() == a2ThreadRef[0] && ++a2AfterCount[0] == 1) {
                        GmsProviderDirectory.onAfterResolve = null;
                        a2Paused.countDown();
                        try { a2Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                        catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                    }
                };
            }
        };
        final ContentProviderHolder[] a2Holder = new ContentProviderHolder[1];
        final Throwable[] a2Err = new Throwable[1];
        Thread a2Thread = new Thread(() -> {
            try { a2Holder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { a2Err[0] = e; }
            finally { b2Release.countDown(); }
        });
        a2ThreadRef[0] = a2Thread;
        a2Thread.setDaemon(true);
        a2Thread.start();
        check(a2Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c2 Thread A paused before commit lock");
        bWaitColl.onHandle = () -> {
            bWaitColl.onHandle = null;
            GmsProviderDirectory.collisionAuthorities.add("auth.other");
            b2InRef.countDown();
            try { b2Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        Thread b2Ref = new Thread(() -> GmsProviderRuntime.ref(hWaitColl.connection, 1, 0));
        b2Ref.setDaemon(true);
        b2Ref.start();
        check(b2InRef.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c2 Thread B inside healthy ref() with collision added");
        GmsM403Flags.onContentCheck = () -> {
            if (Thread.currentThread() == a2ThreadRef[0] && ++a2ContentCount[0] == 1) {
                GmsM403Flags.onContentCheck = null;
                b2Release.countDown();
            }
        };
        a2Resume.countDown();
        a2Thread.join(3000);
        b2Ref.join(3000);
        GmsM403Flags.onContentCheck = null;
        GmsProviderDirectory.collisionAuthorities.remove("auth.other");
        check(a2Holder[0] == null && a2Err[0] instanceof SecurityException,
                "15c2 collision during concurrent ref() wait rejected after recheck");
        GmsProviderRuntime.died(hWaitColl.connection);

        // 15d. Codex A4 + GLM #1: OFF ref(+1, 0) rejection preserves subsequent ref(-1, +1) release conversion
        // matching main (leaseClosed != retiring), AND net int sum overflow (MAX_VALUE + 1) rejects before handle().
        ContentProviderHolder hOffConv = GmsProviderRuntime.acquire("auth.other", true);
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hOffConv.connection, 1, 0),
                "15d OFF rejects positive ref(+1,0)");
        check(GmsProviderRuntime.ref(hOffConv.connection, -1, 1),
                "15d OFF ref(+1,0) rejection preserves ref(-1,+1) release conversion matching main");
        check(GmsProviderRuntime.remove(hOffConv.connection, false),
                "15d final unstable release cleanly removes connection after release conversion");
        GmsM403Flags.contentEnabled = true;

        ContentProviderHolder hIntOv = GmsProviderRuntime.acquire("auth.other", true);
        var bIntOv = tx.bindings.get(tx.bindings.size() - 1);
        GmsM403Flags.contentEnabled = false;
        boolean intSumOvThrew = false;
        try {
            GmsProviderRuntime.ref(hIntOv.connection, Integer.MIN_VALUE, -1);
        } catch (IllegalStateException expected) {
            intSumOvThrew = expected.getMessage() != null && expected.getMessage().contains("Provider reference overflow");
        }
        check(intSumOvThrew && bIntOv.alive && bIntOv.closes == 0,
                "15d ref() net int sum overflow rejected before handle() check");
        GmsM403Flags.contentEnabled = true;
        check(GmsProviderRuntime.remove(hIntOv.connection, true), "15d release hIntOv");

        // 15d4. Codex A3: Same-package component switch during reuse MUST be rejected even when installation identity is unchanged.
        ContentProviderHolder hComp = GmsProviderRuntime.acquire("auth.other", true);
        var bComp = tx.bindings.get(tx.bindings.size() - 1);
        var origResolvedComp = GmsProviderDirectory.map.get("auth.other");
        var switchedComp = makeResolved("auth.other", "com.google.android.gsf", 20010053, 600L);
        switchedComp.info.name = "com.google.android.gsf.ProviderV2";
        bComp.onHandle = () -> {
            bComp.onHandle = null;
            GmsProviderDirectory.map.put("auth.other", switchedComp);
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "15d4 same-package component switch during reuse rejected");
        GmsProviderDirectory.map.put("auth.other", origResolvedComp);
        check(!bComp.alive && bComp.closes >= 1, "15d4 component switch evicted old component lease");

        // 15d5. Codex A2: Stale old-gen acquire MUST NOT died() a newer-gen leaseClosed token before checking currency.
        var staleGenForRet = makeResolved("auth.other", "com.google.android.gsf", 20010053, 550L);
        GmsProviderDirectory.map.put("auth.other", staleGenForRet);
        final var retOldPaused = new java.util.concurrent.CountDownLatch(1);
        final var retOldResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] retOldRef = new Thread[1];
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() == retOldRef[0]) {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                retOldPaused.countDown();
                try { retOldResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] retOldErr = new Throwable[1];
        Thread retOldThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true, staleGenForRet); }
            catch (Throwable e) { retOldErr[0] = e; }
        });
        retOldRef[0] = retOldThread;
        retOldThread.setDaemon(true);
        retOldThread.start();
        check(retOldPaused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d5 stale old-gen paused after precheck");
        GmsProviderDirectory.map.put("auth.other", origResolvedComp);
        ContentProviderHolder hNewGen = GmsProviderRuntime.acquire("auth.other", true);
        var bNewGen = tx.bindings.get(tx.bindings.size() - 1);
        bNewGen.failClose = true;
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hNewGen.connection, 1, 0), "15d5 newer-gen OFF ref(+1,0) sets closeUncertain");
        GmsM403Flags.contentEnabled = true;
        bNewGen.failClose = false;
        retOldResume.countDown();
        retOldThread.join(3000);
        check(retOldErr[0] instanceof SecurityException, "15d5 stale old-gen rejected before touching newer-gen token");
        check(bNewGen.closes == 1, "15d5 stale old-gen did NOT invoke close on newer-gen token");
        check(GmsProviderRuntime.ref(hNewGen.connection, -1, 1),
                "15d5 newer-gen leaseClosed token still allows release conversion");
        check(GmsProviderRuntime.remove(hNewGen.connection, false), "15d5 release newer-gen token");

        // 15d6. Codex A3: Concurrent positive ref(+1,0) MUST NOT commit if reuse failure marked leaseClosed while ref was off-lock.
        ContentProviderHolder hA3 = GmsProviderRuntime.acquire("auth.other", true);
        var bA3 = tx.bindings.get(tx.bindings.size() - 1);
        final var refA3Paused = new java.util.concurrent.CountDownLatch(1);
        final var refA3Resume = new java.util.concurrent.CountDownLatch(1);
        bA3.onHandle = () -> {
            bA3.onHandle = null;
            refA3Paused.countDown();
            try { refA3Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final Throwable[] refA3Err = new Throwable[1];
        final boolean[] refA3Ok = {false};
        Thread refA3Thread = new Thread(() -> {
            try { refA3Ok[0] = GmsProviderRuntime.ref(hA3.connection, 1, 0); }
            catch (Throwable e) { refA3Err[0] = e; }
        });
        refA3Thread.setDaemon(true);
        refA3Thread.start();
        check(refA3Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d6 ref(+1,0) paused inside handle()");
        // Simulate concurrent reuse handle()+close() failure marking leaseClosed=true before ref(+1,0) commits.
        try {
            var fc = GmsProviderRuntime.class.getDeclaredField("connections");
            fc.setAccessible(true);
            var cmap = (java.util.Map<?, ?>) fc.get(null);
            Object connObj = cmap.get(hA3.connection);
            var flc = connObj.getClass().getDeclaredField("leaseClosed");
            flc.setAccessible(true);
            flc.setBoolean(connObj, true);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        refA3Resume.countDown();
        refA3Thread.join(3000);
        check(!refA3Ok[0] && refA3Err[0] instanceof IllegalStateException,
                "15d6 positive ref(+1,0) rejected when leaseClosed set by concurrent reuse failure");
        check(GmsProviderRuntime.ref(hA3.connection, -1, 1),
                "15d6 non-positive ref(-1,+1) STILL succeeds on leaseClosed token");
        check(GmsProviderRuntime.remove(hA3.connection, false), "15d6 release hA3");

        // 15d7. Codex A1: Component A -> B -> A race: B passes requireAuthorityOwnerCurrent for component B, pauses
        // before retireConnectionIfOnAndSeq; authority switches back to A and A reuses existing (advancing reuseSeq);
        // B resumes and MUST NOT kill A's freshly reused lease.
        ContentProviderHolder hCompA = GmsProviderRuntime.acquire("auth.other", true);
        var bCompA = tx.bindings.get(tx.bindings.size() - 1);
        var compAResolved = GmsProviderDirectory.map.get("auth.other");
        var compBResolved = makeResolved("auth.other", "com.google.android.gsf", 20010053, 600L);
        compBResolved.info.name = "com.google.android.gsf.ProviderB";
        GmsProviderDirectory.map.put("auth.other", compBResolved);
        final var bPaused = new java.util.concurrent.CountDownLatch(1);
        final var bResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] bThreadRef = new Thread[1];
        final int[] bResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == bThreadRef[0] && ++bResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                bPaused.countDown();
                try { bResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] bErr = new Throwable[1];
        Thread bThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { bErr[0] = e; }
        });
        bThreadRef[0] = bThread;
        bThread.setDaemon(true);
        bThread.start();
        check(bPaused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d7 B paused right before retireConnectionIfOnAndSeq");
        // Switch authority back to A and reuse hCompA (advancing reuseSeq).
        GmsProviderDirectory.map.put("auth.other", compAResolved);
        ContentProviderHolder hCompAReuse = GmsProviderRuntime.acquire("auth.other", true);
        check(hCompAReuse != null && hCompAReuse.connection == hCompA.connection, "15d7 A reused hCompA advancing reuseSeq");
        bResume.countDown();
        bThread.join(3000);
        check(bErr[0] instanceof SecurityException, "15d7 B rejected after switching back to A");
        check(bCompA.alive && bCompA.closes == 0, "15d7 A->B->A switch did NOT kill freshly reused A lease");
        check(GmsProviderRuntime.remove(hCompAReuse.connection, true), "15d7 release hCompAReuse");
        // 15d7c. GLM #1: Reuse C finished 1st handle() (activeHandleChecks==0) and is paused in off-lock BMS recheck
        // (activeReuses==1, reuseSeq not yet incremented) while stale B enters retireConnectionIfOnAndSeq.
        // activeReuses barrier MUST make B wait until C commits (advancing reuseSeq), so B sees reuseSeq!=expectedSeq
        // and does NOT kill healthy A lease.
        GmsProviderDirectory.map.put("auth.other", compBResolved);
        final var b3Paused = new java.util.concurrent.CountDownLatch(1);
        final var b3Resume = new java.util.concurrent.CountDownLatch(1);
        final var c3Paused = new java.util.concurrent.CountDownLatch(1);
        final var c3Resume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] b3ThreadRef = new Thread[1];
        final Thread[] c3ThreadRef = new Thread[1];
        final int[] b3Res = {0};
        final int[] c3Res = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == b3ThreadRef[0] && ++b3Res[0] == 2) {
                b3Paused.countDown();
                try { b3Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (Thread.currentThread() == c3ThreadRef[0] && ++c3Res[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                c3Paused.countDown();
                try { c3Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] b3Err = new Throwable[1];
        Thread b3Thread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { b3Err[0] = e; }
        });
        b3ThreadRef[0] = b3Thread;
        b3Thread.setDaemon(true);
        b3Thread.start();
        check(b3Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d7c B paused before retire");
        GmsProviderDirectory.map.put("auth.other", compAResolved);
        final ContentProviderHolder[] c3Holder = new ContentProviderHolder[1];
        final Throwable[] c3Err = new Throwable[1];
        Thread c3Thread = new Thread(() -> {
            try { c3Holder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { c3Err[0] = e; }
        });
        c3ThreadRef[0] = c3Thread;
        c3Thread.setDaemon(true);
        c3Thread.start();
        check(c3Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d7c C paused in off-lock BMS recheck after 1st handle");
        b3Resume.countDown();
        long b3Spins = 0;
        while (b3Thread.getState() != Thread.State.WAITING && b3Thread.isAlive() && ++b3Spins < 5_000_000L) {
            Thread.yield();
        }
        check(b3Thread.isAlive() && b3Thread.getState() == Thread.State.WAITING,
                "15d7c stale B waited on activeReuses barrier and did NOT kill concurrently reusing A lease");
        c3Resume.countDown();
        c3Thread.join(3000);
        b3Thread.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(c3Err[0] == null && c3Holder[0] != null && c3Holder[0].connection == hCompA.connection
                && b3Err[0] instanceof SecurityException && bCompA.alive && bCompA.closes == 0,
                "15d7c C committed reuse cleanly and stale B rejected without killing A");
        check(GmsProviderRuntime.remove(c3Holder[0].connection, true), "15d7c release C reuse");
        // 15d7b. Codex A3: 10 healthy old-gen ref(+1,0) calls on A MUST NOT advance reuseSeq or exhaust B's retries;
        // after switching to B, B retires A cleanly and opens B without Provider reuse contention.
        for (int r = 0; r < 10; r++) {
            check(GmsProviderRuntime.ref(hCompA.connection, 1, 0), "15d7b old-gen ref " + r);
        }
        GmsProviderDirectory.map.put("auth.other", compBResolved);
        ContentProviderHolder hCompBNow = GmsProviderRuntime.acquire("auth.other", true);
        check(hCompBNow != null && hCompBNow.connection != hCompA.connection && bCompA.closes == 1,
                "15d7b 10 old-gen ref(+1,0) calls did NOT block B from retiring A");
        check(GmsProviderRuntime.remove(hCompBNow.connection, true), "15d7b release B");
        GmsProviderRuntime.remove(hCompA.connection, true);
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 10L));

        // 15d2. ref() internal Lease.close() failure marks leaseClosed & retains ownership so
        // next acquire() cannot open a second live binding while old close is still failing.
        ContentProviderHolder hRefCloseFail = GmsProviderRuntime.acquire("auth.other", true);
        var bRefCloseFail = tx.bindings.get(tx.bindings.size() - 1);
        bRefCloseFail.alive = false;
        bRefCloseFail.failClose = true;
        boolean refCloseThrew = false;
        try {
            GmsProviderRuntime.ref(hRefCloseFail.connection, 1, 0);
        } catch (IllegalStateException expected) {
            refCloseThrew = true;
        }
        check(refCloseThrew && bRefCloseFail.closes == 1, "15d2 ref() failed with close error retained");
        int opensBeforeRefRetry = tx.opens;
        boolean acqBlockedByRefRetiring = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true);
        } catch (IllegalStateException expected) {
            acqBlockedByRefRetiring = true;
        }
        check(acqBlockedByRefRetiring && tx.opens == opensBeforeRefRetry && bRefCloseFail.closes == 2,
                "15d2 ref() close failure prevented duplicate live binding");
        boolean refConvOk = false;
        try {
            refConvOk = GmsProviderRuntime.ref(hRefCloseFail.connection, -1, 1);
        } catch (IllegalStateException ignored) {
            refConvOk = false;
        }
        check(refConvOk,
                "15d2 caller 1 release conversion STILL succeeds while closeUncertain");
        bRefCloseFail.failClose = false;
        ContentProviderHolder hAfterRefRet = GmsProviderRuntime.acquire("auth.other", true);
        check(hAfterRefRet != null && hAfterRefRet.connection != hRefCloseFail.connection
                && bRefCloseFail.closes == 3 && tx.opens == opensBeforeRefRetry + 1,
                "15d2 once close recovers, next acquire retries old close and opens exactly 1 fresh lease");
        check(!GmsProviderRuntime.ref(hRefCloseFail.connection, 0, 0)
                        && !GmsProviderRuntime.remove(hRefCloseFail.connection, false)
                        && bRefCloseFail.closes == 3,
                "15d2 T1 retry close freed old token and slot cleanly");
        check(GmsProviderRuntime.remove(hAfterRefRet.connection, true), "15d2 release hAfterRefRet");

        // 15d2b. Decision 3b / C4 (Codex R5 #3): With all 128 slots full, an EOF binding whose ref(+1,0) close throws
        // a 1-shot StackOverflowError MUST be closed AND its token/slot freed by the same authority's next acquire() T1
        // retry so acquire() succeeds without hitting Provider connection limit (no extra died()/remove() required).
        java.util.List<ContentProviderHolder> c4CapHolders = new java.util.ArrayList<>();
        for (int ci = 0; ci < 127; ci++) {
            String capAuth = "auth.c4cap." + ci;
            GmsProviderDirectory.map.put(capAuth, makeResolved(capAuth, "com.google.android.gsf", 20010053, 8100L + ci));
            ContentProviderHolder ch = GmsProviderRuntime.acquire(capAuth, true);
            check(ch != null, "15d2b fill slot " + ci);
            c4CapHolders.add(ch);
        }
        GmsProviderDirectory.map.put("auth.c4cap.target", makeResolved("auth.c4cap.target", "com.google.android.gsf", 20010053, 8300L));
        ContentProviderHolder hC4Cap = GmsProviderRuntime.acquire("auth.c4cap.target", true);
        var bC4Cap = tx.bindings.get(tx.bindings.size() - 1);
        bC4Cap.alive = false;
        bC4Cap.failCloseError = new StackOverflowError("15d2b C4 128-cap SOE");
        bC4Cap.failCloseErrorOnce = true;
        boolean c4RefThrew = false;
        try {
            GmsProviderRuntime.ref(hC4Cap.connection, 1, 0);
        } catch (IllegalStateException expected) {
            c4RefThrew = true;
        }
        check(c4RefThrew && bC4Cap.closes == 1, "15d2b EOF ref(+1,0) close threw 1-shot StackOverflowError at 128/128");
        int opensBeforeC4Cap = tx.opens;
        ContentProviderHolder hC4CapNew = GmsProviderRuntime.acquire("auth.c4cap.target", true);
        check(hC4CapNew != null && hC4CapNew.connection != hC4Cap.connection
                        && bC4Cap.closes == 2 && tx.opens == opensBeforeC4Cap + 1,
                "15d2b T1 retry close freed slot at 128/128 and reopened cleanly without Provider connection limit");
        check(!GmsProviderRuntime.remove(hC4Cap.connection, true) && bC4Cap.closes == 2,
                "15d2b old token already freed by T1 retry close");
        check(GmsProviderRuntime.remove(hC4CapNew.connection, true), "15d2b release hC4CapNew");
        for (int ci = 0; ci < c4CapHolders.size(); ci++) {
            check(GmsProviderRuntime.remove(c4CapHolders.get(ci).connection, true), "15d2b release cap " + ci);
            GmsProviderDirectory.map.remove("auth.c4cap." + ci);
        }
        GmsProviderDirectory.map.remove("auth.c4cap.target");

        // 15d3. Codex A4: ON-entered acquire() paused after precheck, then OFF + ref(+1,0) close failure sets closeUncertain;
        // resuming acquire() MUST reject under OFF BEFORE retrying close so ref(-1,+1) release conversion still succeeds.
        ContentProviderHolder hA4 = GmsProviderRuntime.acquire("auth.other", true);
        var bA4 = tx.bindings.get(tx.bindings.size() - 1);
        final var a4Paused = new java.util.concurrent.CountDownLatch(1);
        final var a4Resume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] a4ThreadRef = new Thread[1];
        GmsProviderDirectory.onAfterRequireEnabled = () -> {
            if (Thread.currentThread() == a4ThreadRef[0]) {
                GmsProviderDirectory.onAfterRequireEnabled = null;
                a4Paused.countDown();
                try { a4Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] a4Err = new Throwable[1];
        Thread a4Thread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { a4Err[0] = e; }
        });
        a4ThreadRef[0] = a4Thread;
        a4Thread.setDaemon(true);
        a4Thread.start();
        check(a4Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d3 acquire paused after precheck");
        bA4.failClose = true;
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hA4.connection, 1, 0), "15d3 OFF ref(+1,0) rejected with closeUncertain");
        bA4.failClose = false;
        a4Resume.countDown();
        a4Thread.join(3000);
        check(a4Err[0] instanceof SecurityException, "15d3 paused acquire rejected under OFF");
        check(bA4.closes == 1, "15d3 paused acquire did NOT retry close under OFF");
        check(GmsProviderRuntime.ref(hA4.connection, -1, 1),
                "15d3 OFF ref(-1,+1) release conversion still succeeds after ON-entered acquire paused across OFF");
        check(GmsProviderRuntime.remove(hA4.connection, false), "15d3 final release after conversion succeeds");
        GmsM403Flags.contentEnabled = true;

        // 15d3b. GLM #2: Cleanly closed ref(+1,0) failure (leaseClosed=true, closeUncertain=false) MUST allow
        // concurrent ON acquire() to open a fresh lease WITHOUT retiring/removing caller 1's token, so caller 1's
        // subsequent ref(-1,+1) release conversion STILL succeeds matching main!
        ContentProviderHolder hCleanClosed = GmsProviderRuntime.acquire("auth.other", true);
        var bCleanClosed = tx.bindings.get(tx.bindings.size() - 1);
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hCleanClosed.connection, 1, 0), "15d3b OFF ref(+1,0) cleanly closes lease");
        check(!bCleanClosed.alive && bCleanClosed.closes == 1, "15d3b Lease.handle() cleanly closed binding");
        GmsM403Flags.contentEnabled = true;
        int opensBefore15d3b = tx.opens;
        ContentProviderHolder hFresh15d3b = GmsProviderRuntime.acquire("auth.other", true);
        check(hFresh15d3b != null && hFresh15d3b.connection != hCleanClosed.connection
                && tx.opens == opensBefore15d3b + 1 && bCleanClosed.closes == 1,
                "15d3b concurrent ON acquire did NOT touch or block on cleanly closed lease");
        check(GmsProviderRuntime.ref(hCleanClosed.connection, -1, 1),
                "15d3b caller 1 ref(-1,+1) release conversion STILL succeeds after concurrent ON acquire");
        check(GmsProviderRuntime.remove(hCleanClosed.connection, false), "15d3b release hCleanClosed");
        check(GmsProviderRuntime.remove(hFresh15d3b.connection, true), "15d3b release hFresh15d3b");

        // 15d3c. Decision 1a (R9): Multi-holder (total >= 2) OFF ref(+1,0) rejects WITHOUT closing shared binding.
        // Covers: 15d3c-1 direct OFF, 15d3c-2 mid-handle ON->OFF, 15d3c-3 total=1->2 concurrent reuse race before OFF,
        // and 15d3c-4 OFF->ON flip reusing the preserved shared binding with zero new opens.
        ContentProviderHolder hMh1 = GmsProviderRuntime.acquire("auth.other", true);
        ContentProviderHolder hMh2 = GmsProviderRuntime.acquire("auth.other", true);
        var bMh = tx.bindings.get(tx.bindings.size() - 1);
        check(hMh1.connection == hMh2.connection, "15d3c shared binding total==2");
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hMh1.connection, 1, 0),
                "15d3c-1 multi-holder direct OFF ref(+1,0) rejected");
        check(bMh.alive && bMh.closes == 0,
                "15d3c-1 multi-holder direct OFF ref(+1,0) preserved shared binding");
        // 15d3c-4: OFF->ON flip still reuses the preserved shared binding with zero new opens.
        GmsM403Flags.contentEnabled = true;
        int opensBeforeMhFlip = tx.opens;
        ContentProviderHolder hMh3 = GmsProviderRuntime.acquire("auth.other", true);
        check(hMh3 != null && hMh3.connection == hMh1.connection && tx.opens == opensBeforeMhFlip && bMh.closes == 0,
                "15d3c-4 OFF->ON reused preserved shared binding with zero extra opens");
        check(GmsProviderRuntime.remove(hMh3.connection, true), "15d3c-4 release hMh3");
        // 15d3c-2: mid-handle ON->OFF while total==2 rejects WITHOUT closing shared binding.
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            GmsM403Flags.contentEnabled = false;
        };
        denied(() -> GmsProviderRuntime.ref(hMh1.connection, 1, 0),
                "15d3c-2 mid-handle ON->OFF on multi-holder rejected");
        GmsProviderDirectory.onRequireEnabled = null;
        GmsM403Flags.contentEnabled = true;
        check(bMh.alive && bMh.closes == 0,
                "15d3c-2 mid-handle ON->OFF on multi-holder preserved shared binding");
        check(GmsProviderRuntime.remove(hMh2.connection, true), "15d3c release hMh2");
        check(GmsProviderRuntime.remove(hMh1.connection, true) && !bMh.alive && bMh.closes == 1,
                "15d3c final holder release closed shared binding once");
        // 15d3c-3: total==1 with concurrent acquire() deterministically pinned in off-lock reuse recheck (activeReuses==1)
        // while ref(+1,0) hits mid-handle ON->OFF -> live soleNow check under lock MUST see activeReuses>0 and preserve shared binding!
        ContentProviderHolder hRaceMh = GmsProviderRuntime.acquire("auth.other", true);
        var bRaceMh = tx.bindings.get(tx.bindings.size() - 1);
        final var raceAcqPinned = new java.util.concurrent.CountDownLatch(1);
        final var raceAcqRelease = new java.util.concurrent.CountDownLatch(1);
        final Thread[] raceAcqThreadRef = new Thread[1];
        final int[] raceAcqRes = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == raceAcqThreadRef[0] && ++raceAcqRes[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                raceAcqPinned.countDown();
                try { raceAcqRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] raceAcqErr = new Throwable[1];
        Thread raceAcqT = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable t) { raceAcqErr[0] = t; }
        });
        raceAcqThreadRef[0] = raceAcqT;
        raceAcqT.setDaemon(true);
        raceAcqT.start();
        check(raceAcqPinned.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d3c-3 concurrent acquire pinned with activeReuses==1");
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            GmsM403Flags.contentEnabled = false;
        };
        final Throwable[] raceMhErr = new Throwable[1];
        Thread raceMhT = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRaceMh.connection, 1, 0); }
            catch (Throwable t) { raceMhErr[0] = t; }
        });
        raceMhT.setDaemon(true);
        raceMhT.start();
        raceMhT.join(3000);
        boolean aliveWhileReusePinned = bRaceMh.alive && bRaceMh.closes == 0;
        raceAcqRelease.countDown();
        raceAcqT.join(3000);
        GmsM403Flags.contentEnabled = true;
        GmsProviderDirectory.onRequireEnabled = null;
        GmsProviderDirectory.onAfterResolve = null;
        check(raceMhErr[0] instanceof SecurityException && raceAcqErr[0] instanceof SecurityException
                        && aliveWhileReusePinned && bRaceMh.alive && bRaceMh.closes == 0,
                "15d3c-3 concurrent activeReuses race before OFF preserved shared binding");
        check(GmsProviderRuntime.remove(hRaceMh.connection, true) && !bRaceMh.alive && bRaceMh.closes == 1,
                "15d3c-3 release hRaceMh");

        // 15d3d. Decision 1a (R10): Single-holder (total == 1) OFF ref(+1,0) closes sole binding matching main
        // across all timings: mid-handle ON->OFF (15d3d-2), pre-commit Lock#2 ON->OFF (15d3d-3), and post-wait OFF (15d3d-4).
        ContentProviderHolder hSoleMid = GmsProviderRuntime.acquire("auth.other", true);
        var bSoleMid = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            GmsM403Flags.contentEnabled = false;
        };
        denied(() -> GmsProviderRuntime.ref(hSoleMid.connection, 1, 0),
                "15d3d-2 mid-handle ON->OFF on single-holder rejected");
        GmsProviderDirectory.onRequireEnabled = null;
        GmsM403Flags.contentEnabled = true;
        check(!bSoleMid.alive && bSoleMid.closes == 1,
                "15d3d-2 mid-handle ON->OFF on single-holder closed sole binding matching main");
        check(GmsProviderRuntime.remove(hSoleMid.connection, true) && bSoleMid.closes == 1,
                "15d3d-2 remove cleaned up closed sole token with zero double-close");

        ContentProviderHolder hSolePost = GmsProviderRuntime.acquire("auth.other", true);
        var bSolePost = tx.bindings.get(tx.bindings.size() - 1);
        bSolePost.onHandle = () -> {
            bSolePost.onHandle = null;
            // Runs inside Lease.handle() AFTER isLeaseCurrent() returned true, so OFF is first observed at Lock #2 (!waited).
            GmsM403Flags.contentEnabled = false;
        };
        denied(() -> GmsProviderRuntime.ref(hSolePost.connection, 1, 0),
                "15d3d-3 pre-commit Lock#2 ON->OFF on single-holder rejected");
        GmsM403Flags.contentEnabled = true;
        check(!bSolePost.alive && bSolePost.closes == 1,
                "15d3d-3 pre-commit Lock#2 ON->OFF on single-holder closed sole binding matching main");
        check(GmsProviderRuntime.remove(hSolePost.connection, true) && bSolePost.closes == 1,
                "15d3d-3 remove cleaned up closed sole token with zero double-close");

        // 15d3d-4: Post-wait single-holder OFF: sw1 waits behind sw2 on activeHandleChecks; both enter handle() via
        // deterministic monitor contention (no holding Lease monitor across onRequireEnabled), then flag flips OFF ->
        // sw2 rejects in Lock#2 without committing/closing (since sw1 is waiting), sw1 wakes up as sole holder and
        // closes sole binding matching main.
        ContentProviderHolder hSoleWait = GmsProviderRuntime.acquire("auth.other", true);
        var bSoleWait = tx.bindings.get(tx.bindings.size() - 1);
        final var sw1Ent = new java.util.concurrent.CountDownLatch(1);
        final var sw1Rel = new java.util.concurrent.CountDownLatch(1);
        final var sw2Ent = new java.util.concurrent.CountDownLatch(1);
        final var sw2Rel = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger swSeq = new java.util.concurrent.atomic.AtomicInteger();
        bSoleWait.onHandle = () -> {
            int n = swSeq.incrementAndGet();
            if (n == 1) {
                sw1Ent.countDown();
                try { sw1Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                sw2Ent.countDown();
                try { sw2Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] sw1Err = new Throwable[1];
        Thread sw1T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hSoleWait.connection, 1, 0); }
            catch (Throwable t) { sw1Err[0] = t; }
        });
        sw1T.setDaemon(true);
        sw1T.start();
        check(sw1Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d3d-4 sw1 entered handle");
        final Throwable[] sw2Err = new Throwable[1];
        Thread sw2T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hSoleWait.connection, 1, 0); }
            catch (Throwable t) { sw2Err[0] = t; }
        });
        sw2T.setDaemon(true);
        sw2T.start();
        long sw2BlkSpins = 0;
        while (sw2T.getState() != Thread.State.BLOCKED && sw2T.isAlive() && ++sw2BlkSpins < 5_000_000L) {
            Thread.yield();
        }
        check(sw2T.getState() == Thread.State.BLOCKED, "15d3d-4 sw2 blocked on lease monitor");
        sw1Rel.countDown();
        check(sw2Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d3d-4 sw2 entered handle");
        long sw1WaitSpins = 0;
        while (sw1T.getState() != Thread.State.WAITING && sw1T.isAlive() && ++sw1WaitSpins < 5_000_000L) {
            Thread.yield();
        }
        check(sw1T.getState() == Thread.State.WAITING, "15d3d-4 sw1 waiting on sw2 activeHandleChecks");
        bSoleWait.onHandle = null;
        GmsM403Flags.contentEnabled = false;
        sw2Rel.countDown();
        sw2T.join(3000);
        sw1T.join(3000);
        GmsM403Flags.contentEnabled = true;
        check(sw2Err[0] instanceof SecurityException && sw1Err[0] instanceof SecurityException
                        && !bSoleWait.alive && bSoleWait.closes == 1,
                "15d3d-4 post-wait single-holder OFF closed sole binding matching main");
        check(GmsProviderRuntime.remove(hSoleWait.connection, true) && bSoleWait.closes == 1,
                "15d3d-4 remove cleaned up closed sole token with zero double-close");

        // 15d3g. Codex R6 A1 (R10 / 1a): Flipping OFF right as session.requireCurrent() finishes — even if flipped
        // back ON during target BMS — MUST reject BEFORE entering resolved.requireEnabledCurrent() with
        // SecurityException("Provider route disabled"), closing sole holder once (matching main) and preserving multi-holder.
        GmsProviderDirectory.map.put("auth.midoff", makeResolved("auth.midoff", "com.google.android.gsf", 20010053, 8821L));
        ContentProviderHolder hMidOffSole = GmsProviderRuntime.acquire("auth.midoff", true);
        var bMidOffSole = tx.bindings.get(tx.bindings.size() - 1);
        final boolean[] midOffSoleEnteredBms = {false};
        GmsM403Runtime.onAfterSessionCurrent = () -> {
            GmsM403Runtime.onAfterSessionCurrent = null;
            GmsM403Flags.contentEnabled = false;
        };
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            midOffSoleEnteredBms[0] = true;
            GmsM403Flags.contentEnabled = true;
        };
        Throwable midOffSoleErr = null;
        boolean midOffSoleRet = false;
        try {
            midOffSoleRet = GmsProviderRuntime.ref(hMidOffSole.connection, 1, 0);
        } catch (Throwable t) {
            midOffSoleErr = t;
        } finally {
            GmsM403Runtime.onAfterSessionCurrent = null;
            GmsProviderDirectory.onRequireEnabled = null;
            GmsM403Flags.contentEnabled = true;
        }
        check(!midOffSoleRet && midOffSoleErr instanceof SecurityException
                        && "Provider route disabled".equals(midOffSoleErr.getMessage())
                        && !midOffSoleEnteredBms[0] && !bMidOffSole.alive && bMidOffSole.closes == 1,
                "15d3g single-holder OFF after session.requireCurrent() rejected BEFORE target BMS and closed sole binding (A1)");
        check(GmsProviderRuntime.remove(hMidOffSole.connection, true) && bMidOffSole.closes == 1,
                "15d3g release hMidOffSole");
        // Multi-holder same timing: MUST reject BEFORE target BMS and preserve shared binding (alive=true, closes=0).
        ContentProviderHolder hMidOffMulti1 = GmsProviderRuntime.acquire("auth.midoff", true);
        ContentProviderHolder hMidOffMulti2 = GmsProviderRuntime.acquire("auth.midoff", true);
        var bMidOffMulti = tx.bindings.get(tx.bindings.size() - 1);
        final boolean[] midOffMultiEnteredBms = {false};
        GmsM403Runtime.onAfterSessionCurrent = () -> {
            GmsM403Runtime.onAfterSessionCurrent = null;
            GmsM403Flags.contentEnabled = false;
        };
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            midOffMultiEnteredBms[0] = true;
            GmsM403Flags.contentEnabled = true;
        };
        Throwable midOffMultiErr = null;
        boolean midOffMultiRet = false;
        try {
            midOffMultiRet = GmsProviderRuntime.ref(hMidOffMulti1.connection, 1, 0);
        } catch (Throwable t) {
            midOffMultiErr = t;
        } finally {
            GmsM403Runtime.onAfterSessionCurrent = null;
            GmsProviderDirectory.onRequireEnabled = null;
            GmsM403Flags.contentEnabled = true;
        }
        check(!midOffMultiRet && midOffMultiErr instanceof SecurityException
                        && "Provider route disabled".equals(midOffMultiErr.getMessage())
                        && !midOffMultiEnteredBms[0] && bMidOffMulti.alive && bMidOffMulti.closes == 0,
                "15d3g multi-holder OFF after session.requireCurrent() rejected BEFORE target BMS and preserved shared binding (A1)");
        check(GmsProviderRuntime.remove(hMidOffMulti2.connection, true) && bMidOffMulti.closes == 0, "15d3g release multi2");
        check(GmsProviderRuntime.remove(hMidOffMulti1.connection, true) && bMidOffMulti.closes == 1, "15d3g release multi1");

        // 15d3f. Codex R5 Finding #1 (1a / R9): ref(+1,0) entered while OFF and handleCommitWaiters>0 MUST reject
        // immediately with SecurityException (preserving shared binding) instead of waiting on connections.wait()
        // and succeeding after a subsequent OFF->ON flip.
        ContentProviderHolder hOffGate = GmsProviderRuntime.acquire("auth.other", true);
        var bOffGate = tx.bindings.get(tx.bindings.size() - 1);
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hOffGate.connection);
            var fGate = cObj.getClass().getDeclaredField("handleCommitWaiters");
            fGate.setAccessible(true);
            synchronized (connMap) { fGate.setInt(cObj, 1); }
            GmsM403Flags.contentEnabled = false;
            final boolean[] offGateRefOk = {false};
            final Throwable[] offGateRefErr = new Throwable[1];
            final var offGateDone = new java.util.concurrent.CountDownLatch(1);
            Thread offGateT = new Thread(() -> {
                try { offGateRefOk[0] = GmsProviderRuntime.ref(hOffGate.connection, 1, 0); }
                catch (Throwable t) { offGateRefErr[0] = t; }
                finally { offGateDone.countDown(); }
            });
            offGateT.setDaemon(true);
            offGateT.start();
            boolean offGateWaited = false;
            while (offGateDone.getCount() > 0 && offGateT.isAlive()) {
                if (offGateT.getState() == Thread.State.WAITING) {
                    offGateWaited = true;
                    break;
                }
                Thread.yield();
            }
            if (offGateWaited) {
                GmsM403Flags.contentEnabled = true;
                synchronized (connMap) { fGate.setInt(cObj, 0); connMap.notifyAll(); }
            }
            offGateT.join(3000);
            synchronized (connMap) { fGate.setInt(cObj, 0); connMap.notifyAll(); }
            GmsM403Flags.contentEnabled = true;
            check(!offGateWaited && !offGateRefOk[0] && offGateRefErr[0] instanceof SecurityException
                            && bOffGate.alive && bOffGate.closes == 0,
                    "15d3f OFF-entered ref(+1,0) while handleCommitWaiters>0 rejected immediately instead of waiting for OFF->ON");
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d3f reflection setup failed", roe);
        } finally {
            GmsM403Flags.contentEnabled = true;
        }
        check(GmsProviderRuntime.remove(hOffGate.connection, true) && !bOffGate.alive && bOffGate.closes == 1,
                "15d3f release hOffGate");

        // 15e. Integer overflow guard (Codex A3): reuse and ref() MUST NOT wrap stable/unstable to negative
        // and MUST NOT kill the healthy live lease on overflow.
        ContentProviderHolder hOv = GmsProviderRuntime.acquire("auth.other", true);
        var bOv = tx.bindings.get(tx.bindings.size() - 1);
        check(GmsProviderRuntime.ref(hOv.connection, Integer.MAX_VALUE - 1, 0), "15e ref() reaches Integer.MAX_VALUE");
        boolean refOvThrew = false;
        try {
            GmsProviderRuntime.ref(hOv.connection, 1, 0);
        } catch (IllegalStateException expected) {
            refOvThrew = true;
        }
        check(refOvThrew && bOv.alive && bOv.closes == 0, "15e ref() overflow rejected without killing live lease");
        boolean reuseOvThrew = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true);
        } catch (IllegalStateException expected) {
            reuseOvThrew = true;
        }
        check(reuseOvThrew && bOv.alive && bOv.closes == 0, "15e reuse overflow rejected without killing live lease");
        check(GmsProviderRuntime.ref(hOv.connection, -(Integer.MAX_VALUE - 1), 0), "15e ref() decrements back to 1");
        check(GmsProviderRuntime.remove(hOv.connection, true) && !bOv.alive && bOv.closes == 1,
                "15e healthy lease still releases cleanly after overflow rejection");

        // 15f. Cold-start IOException + close() failure propagates close error (Codex B1, matching main)
        // while keeping lease tracked in pendingCloses.
        tx.onCreated = b -> {
            tx.onCreated = null;
            final int[] hCalls = {0};
            b.onHandle = () -> {
                // 1st binding.handle() runs AFTER client.acquire()'s isAlive() check, so client.acquire()
                // succeeds returning Lease and post-acquire lease.handle() hits !alive -> handleFailed branch.
                if (++hCalls[0] == 1) {
                    b.alive = false;
                    b.failClose = true;
                }
            };
        };
        boolean coldCloseErrPropagated = false;
        try {
            ContentProviderHolder hFail = GmsProviderRuntime.acquire("auth.other", true);
            check(hFail == null, "unreachable when close fails");
        } catch (IllegalStateException expected) {
            coldCloseErrPropagated = true;
        }
        var bColdFail = tx.bindings.get(tx.bindings.size() - 1);
        check(coldCloseErrPropagated,
                "15f cold-start IOException + close failure propagated RuntimeException instead of null");
        bColdFail.failClose = false;
        check(GmsProviderRuntime.drainPendingCloses() == 1, "15f drainPendingCloses returned 1 drained entry");
        check(!bColdFail.alive, "15f pending close drained cleanly after failClose cleared");

        // 15f2. Decision 3b (C6): Cold-start non-IOException failure (SecurityException) + persistent Error from lease.close()
        // MUST NOT double-close (closes==1), MUST propagate Error directly, MUST retain pendingCloses ownership while failing,
        // and once Error clears, drainPendingCloses() MUST complete close and unblock authority (no permanent ban).
        GmsProviderDirectory.map.put("auth.errclose", makeResolved("auth.errclose", "com.google.android.gsf", 20010053, 880L));
        tx.onCreated = b -> {
            tx.onCreated = null;
            final int[] hCalls = {0};
            b.onHandle = () -> {
                if (++hCalls[0] == 2) {
                    b.failCloseError = new AssertionError("fatal close error");
                    b.onClose = null;
                    throw new SecurityException("post-open security failure");
                }
            };
        };
        boolean coldErrorPropagated = false;
        try {
            GmsProviderRuntime.acquire("auth.errclose", true);
        } catch (Throwable expected) {
            coldErrorPropagated = expected instanceof AssertionError && "fatal close error".equals(expected.getMessage());
        }
        var bColdErr = tx.bindings.get(tx.bindings.size() - 1);
        check(coldErrorPropagated,
                "15f2 cold-start SecurityException + Error close failure propagated Error directly");
        check(bColdErr.closes == 1, "15f2 cold-start handle() failure did NOT double-close");
        boolean drainWhileFailingThrew = false;
        try {
            GmsProviderRuntime.drainPendingCloses();
        } catch (AssertionError expected) {
            drainWhileFailingThrew = true;
        }
        check(drainWhileFailingThrew && bColdErr.closes == 2,
                "15f2 drainPendingCloses retried failing Error close and propagated Error without leaving closing stuck");
        boolean drainWhileFailingThrew2 = false;
        try {
            GmsProviderRuntime.drainPendingCloses();
        } catch (AssertionError expected) {
            drainWhileFailingThrew2 = true;
        }
        check(drainWhileFailingThrew2 && bColdErr.closes == 3,
                "15f2 second drainPendingCloses also retried Error close (closing flag was NOT left stuck)");
        int opensBeforeErrRetry = tx.opens;
        boolean errCloseStillBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.errclose", true);
        } catch (AssertionError expected) {
            errCloseStillBlocked = true;
        }
        check(errCloseStillBlocked && tx.opens == opensBeforeErrRetry && bColdErr.closes == 4,
                "15f2 while Error persists, acquire() retries once and refuses duplicate cold open");
        bColdErr.failCloseError = null;
        check(GmsProviderRuntime.drainPendingCloses() == 1 && !bColdErr.alive && bColdErr.closes == 5,
                "15f2 once close Error cleared, drainPendingCloses retried and closed cleanly");
        ContentProviderHolder hColdErrRec = GmsProviderRuntime.acquire("auth.errclose", true);
        check(hColdErrRec != null && hColdErrRec.connection != null && tx.opens == opensBeforeErrRetry + 1,
                "15f2 authority recovered cleanly after close succeeded (Decision 3b)");
        check(GmsProviderRuntime.remove(hColdErrRec.connection, true), "15f2 release hColdErrRec");

        // 15d10. Decision 3b (C4/C6): ref(+1,0) close failure with Error on already-EOF binding marks closeUncertain=true;
        // while Error persists, acquire()/remove()/died() retry and fail without opening duplicate, ref(-1,+1) still works;
        // once Error clears, died() completes close and unblocks authority cleanly (zero permanent authority ban).
        GmsProviderDirectory.map.put("auth.oomref", makeResolved("auth.oomref", "com.google.android.gsf", 20010053, 890L));
        ContentProviderHolder hOomRef = GmsProviderRuntime.acquire("auth.oomref", true);
        var bOomRef = tx.bindings.get(tx.bindings.size() - 1);
        bOomRef.alive = false;
        bOomRef.failCloseError = new OutOfMemoryError("D2Channel.close OOM");
        boolean oomRefThrew = false;
        try {
            GmsProviderRuntime.ref(hOomRef.connection, 1, 0);
        } catch (IllegalStateException expected) {
            oomRefThrew = true;
        }
        check(oomRefThrew && bOomRef.closes == 1, "15d10 ref(+1,0) failed with OOM suppressed on IOException");
        int opensBeforeOomAcq = tx.opens;
        boolean oomAcqBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.oomref", true);
        } catch (OutOfMemoryError expected) {
            oomAcqBlocked = true;
        }
        check(oomAcqBlocked && tx.opens == opensBeforeOomAcq && bOomRef.closes == 2,
                "15d10 while OOM persists, acquire() retried close and refused duplicate binding");
        check(GmsProviderRuntime.ref(hOomRef.connection, -1, 1),
                "15d10 caller 1 ref(-1,+1) release conversion still works while closeUncertain");
        boolean oomRemoveBlocked = false;
        try {
            GmsProviderRuntime.remove(hOomRef.connection, false);
        } catch (OutOfMemoryError expected) {
            oomRemoveBlocked = true;
        }
        check(oomRemoveBlocked && bOomRef.closes == 3, "15d10 remove() retried close and retained ownership on OOM");
        boolean oomDiedBlocked = false;
        try {
            GmsProviderRuntime.died(hOomRef.connection);
        } catch (OutOfMemoryError expected) {
            oomDiedBlocked = true;
        }
        check(oomDiedBlocked && bOomRef.closes == 4, "15d10 died() retried close and retained ownership on OOM");
        bOomRef.failCloseError = null;
        check(GmsProviderRuntime.died(hOomRef.connection) && bOomRef.closes == 5,
                "15d10 once OOM cleared, died() completed close and freed token (Decision 3b)");
        ContentProviderHolder hOomRefRec = GmsProviderRuntime.acquire("auth.oomref", true);
        check(hOomRefRec != null && hOomRefRec.connection != null && tx.opens == opensBeforeOomAcq + 1,
                "15d10 authority reopened cleanly after died() succeeded (Decision 3b)");
        check(GmsProviderRuntime.remove(hOomRefRec.connection, true), "15d10 release hOomRefRec");

        // 15d11. Decision 3b (C3 + C4 + C6): remove() hitting 1-shot Error on close() retains closeUncertain ownership
        // across ALL three timings — C3 pre-release (alive=true, StackOverflowError), C4 already-EOF before remove()
        // (alive=false, StackOverflowError, Codex R4 A3), and C6 mid-close (alive: true->false, OutOfMemoryError) —
        // blocks duplicate while failing, and recovers cleanly via died() once Error clears (zero permanent ban).
        // C3: pre-release 1-shot StackOverflowError (alive=true).
        GmsProviderDirectory.map.put("auth.remerr", makeResolved("auth.remerr", "com.google.android.gsf", 20010053, 895L));
        ContentProviderHolder hRemC3 = GmsProviderRuntime.acquire("auth.remerr", true);
        var bRemC3 = tx.bindings.get(tx.bindings.size() - 1);
        bRemC3.failCloseError = new StackOverflowError("C3 pre-release SOE");
        int aliveCallsBeforeC3 = bRemC3.isAliveCalls;
        boolean remC3Caught = false;
        try {
            GmsProviderRuntime.remove(hRemC3.connection, true);
        } catch (StackOverflowError expected) {
            remC3Caught = true;
        }
        check(remC3Caught && bRemC3.alive && bRemC3.closes == 1 && bRemC3.isAliveCalls == aliveCallsBeforeC3,
                "15d11 C3 remove() propagated StackOverflowError with zero extra isAlive() probe (C7)");
        int opensBeforeC3 = tx.opens;
        boolean remC3AcqBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.remerr", true);
        } catch (StackOverflowError expected) {
            remC3AcqBlocked = true;
        }
        check(remC3AcqBlocked && tx.opens == opensBeforeC3 && bRemC3.closes == 2 && bRemC3.isAliveCalls == aliveCallsBeforeC3,
                "15d11 C3 acquire() blocked duplicate while StackOverflowError persisted with zero extra isAlive() probe");
        bRemC3.failCloseError = null;
        check(GmsProviderRuntime.died(hRemC3.connection) && !bRemC3.alive && bRemC3.closes == 3 && bRemC3.isAliveCalls == aliveCallsBeforeC3,
                "15d11 C3 died() completed close and freed slot after pre-release StackOverflowError");
        ContentProviderHolder hRemC3Rec = GmsProviderRuntime.acquire("auth.remerr", true);
        check(hRemC3Rec != null && tx.opens == opensBeforeC3 + 1, "15d11 C3 reopened cleanly after died()");
        check(GmsProviderRuntime.remove(hRemC3Rec.connection, true), "15d11 C3 release hRemC3Rec");

        // C4 (Codex R4 A3): already-EOF (alive=false) BEFORE remove() + 1-shot StackOverflowError -> retryable via died()!
        ContentProviderHolder hRemC4 = GmsProviderRuntime.acquire("auth.remerr", true);
        var bRemC4 = tx.bindings.get(tx.bindings.size() - 1);
        bRemC4.alive = false;
        bRemC4.failCloseError = new StackOverflowError("C4 already-EOF pre-release SOE");
        bRemC4.failCloseErrorOnce = true;
        int aliveCallsBeforeC4 = bRemC4.isAliveCalls;
        boolean remC4Caught = false;
        try {
            GmsProviderRuntime.remove(hRemC4.connection, true);
        } catch (StackOverflowError expected) {
            remC4Caught = true;
        }
        check(remC4Caught && bRemC4.closes == 1 && bRemC4.isAliveCalls == aliveCallsBeforeC4,
                "15d11 C4 already-EOF remove() propagated 1-shot StackOverflowError with zero extra isAlive() probe (C7)");
        check(GmsProviderRuntime.died(hRemC4.connection) && bRemC4.closes == 2 && bRemC4.isAliveCalls == aliveCallsBeforeC4,
                "15d11 C4 already-EOF died() completed retry close and freed slot (Decision 3b)");
        int opensBeforeC4Rec = tx.opens;
        ContentProviderHolder hRemC4Rec = GmsProviderRuntime.acquire("auth.remerr", true);
        check(hRemC4Rec != null && tx.opens == opensBeforeC4Rec + 1, "15d11 C4 reopened cleanly after died()");
        check(GmsProviderRuntime.remove(hRemC4Rec.connection, true), "15d11 C4 release hRemC4Rec");

        // C6: mid-close (alive: true->false during close()) 1-shot OutOfMemoryError -> retryable via died() / T1!
        ContentProviderHolder hRemC6 = GmsProviderRuntime.acquire("auth.remerr", true);
        var bRemC6 = tx.bindings.get(tx.bindings.size() - 1);
        bRemC6.onClose = () -> {
            bRemC6.onClose = null;
            bRemC6.alive = false;
            throw new OutOfMemoryError("C6 mid-close OOM after alive=false");
        };
        int aliveCallsBeforeC6 = bRemC6.isAliveCalls;
        boolean remC6Caught = false;
        try {
            GmsProviderRuntime.remove(hRemC6.connection, true);
        } catch (OutOfMemoryError expected) {
            remC6Caught = true;
        }
        check(remC6Caught && !bRemC6.alive && bRemC6.closes == 1 && bRemC6.isAliveCalls == aliveCallsBeforeC6,
                "15d11 C6 mid-close remove() propagated OOM with zero extra isAlive() probe (C7)");
        int opensBeforeC6Rec = tx.opens;
        ContentProviderHolder hRemC6Rec = GmsProviderRuntime.acquire("auth.remerr", true);
        check(hRemC6Rec != null && bRemC6.closes == 2 && tx.opens == opensBeforeC6Rec + 1 && bRemC6.isAliveCalls == aliveCallsBeforeC6,
                "15d11 C6 T1 acquire() retried close and reopened cleanly (Decision 3b)");
        check(GmsProviderRuntime.remove(hRemC6Rec.connection, true), "15d11 C6 release hRemC6Rec");

        // 15d12. Codex A2/A4: 12 unrelated authority notifications while a healthy ref() holds activeHandleChecks>0
        // MUST NOT cause spurious Provider reuse contention on reuse.
        ContentProviderHolder hNoise = GmsProviderRuntime.acquire("auth.other", true);
        var bNoise = tx.bindings.get(tx.bindings.size() - 1);
        final var noiseReusePaused = new java.util.concurrent.CountDownLatch(1);
        final var noiseReuseResume = new java.util.concurrent.CountDownLatch(1);
        final var noiseRefEntered = new java.util.concurrent.CountDownLatch(1);
        final var noiseRefRelease = new java.util.concurrent.CountDownLatch(1);
        final Thread[] noiseReuseRef = new Thread[1];
        final Thread[] noiseRefThreadRef = new Thread[1];
        final int[] noiseResCalls = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == noiseReuseRef[0] && ++noiseResCalls[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                noiseReusePaused.countDown();
                try { noiseReuseResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final ContentProviderHolder[] noiseReuseHolder = new ContentProviderHolder[1];
        final Throwable[] noiseReuseErr = new Throwable[1];
        Thread noiseReuseThread = new Thread(() -> {
            try { noiseReuseHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { noiseReuseErr[0] = e; }
            finally { noiseRefRelease.countDown(); }
        });
        noiseReuseRef[0] = noiseReuseThread;
        noiseReuseThread.setDaemon(true);
        noiseReuseThread.start();
        check(noiseReusePaused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d12 reuse paused before commit lock");
        bNoise.onHandle = () -> {
            if (Thread.currentThread() == noiseRefThreadRef[0]) {
                bNoise.onHandle = null;
                noiseRefEntered.countDown();
                try { noiseRefRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final boolean[] noiseRefOk = {false};
        Thread noiseRefThread = new Thread(() -> noiseRefOk[0] = GmsProviderRuntime.ref(hNoise.connection, 1, 0));
        noiseRefThreadRef[0] = noiseRefThread;
        noiseRefThread.setDaemon(true);
        noiseRefThread.start();
        check(noiseRefEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d12 healthy ref paused in handle");
        noiseReuseResume.countDown();
        long nSpins = 0;
        while (noiseReuseThread.getState() != Thread.State.WAITING && noiseReuseThread.isAlive() && ++nSpins < 5_000_000L) {
            Thread.yield();
        }
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            Object connMonitor = connField.get(null);
            for (int n = 0; n < 12; n++) {
                synchronized (connMonitor) { connMonitor.notifyAll(); }
                Thread.yield();
            }
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        noiseRefRelease.countDown();
        noiseRefThread.join(3000);
        noiseReuseThread.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(noiseRefOk[0] && noiseReuseErr[0] == null && noiseReuseHolder[0] != null
                && noiseReuseHolder[0].connection == hNoise.connection,
                "15d12 12 unrelated notifyAll wakeups did NOT trigger spurious reuse contention");
        check(GmsProviderRuntime.remove(noiseReuseHolder[0].connection, true), "15d12 release reuse");
        check(GmsProviderRuntime.remove(hNoise.connection, true), "15d12 release ref");
        check(GmsProviderRuntime.remove(hNoise.connection, true), "15d12 release hNoise");

        // 15f3. Decision 3b (C6): client.acquire() failing on 1st binding.handle() with a suppressed close Error
        // MUST park TrackedBinding in pendingCloses, propagate the Error directly, block while failing, and recover once cleared.
        GmsProviderDirectory.map.put("auth.acqfail", makeResolved("auth.acqfail", "com.google.android.gsf", 20010053, 898L));
        final FakeBinding[] acqFailBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            acqFailBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                b.failCloseError = new OutOfMemoryError("acquire close OOM");
                throw new IllegalStateException("acquire handle validation failed");
            };
        };
        boolean acqErrPropagated = false;
        try {
            GmsProviderRuntime.acquire("auth.acqfail", true);
        } catch (Throwable expected) {
            acqErrPropagated = expected instanceof OutOfMemoryError;
        }
        int opensAfterAcqFail = tx.opens;
        boolean acqFailBlocksNext = false;
        try {
            GmsProviderRuntime.acquire("auth.acqfail", true);
        } catch (OutOfMemoryError expected) {
            acqFailBlocksNext = true;
        }
        check(acqErrPropagated && acqFailBlocksNext && tx.opens == opensAfterAcqFail,
                "15f3 client.acquire() suppressed close Error propagated and blocked authority while failing");
        acqFailBinding[0].failCloseError = null;
        ContentProviderHolder hAcqFailRec = GmsProviderRuntime.acquire("auth.acqfail", true);
        check(hAcqFailRec != null && tx.opens == opensAfterAcqFail + 1,
                "15f3 once OOM cleared, T1 retried pending TrackedBinding and recovered authority (Decision 3b)");
        check(GmsProviderRuntime.remove(hAcqFailRec.connection, true), "15f3 release hAcqFailRec");

        // 15d13. Decision 3b: remove() racing with in-flight ref(+1,0) whose Lease.handle() hits persistent OOM on close()
        // MUST wait for activeHandleChecks==0 so closeUncertain is published BEFORE remove() runs; while OOM persists,
        // remove() retries and propagates OOM (retaining ownership); once cleared, died() completes close cleanly.
        GmsProviderDirectory.map.put("auth.remrace", makeResolved("auth.remrace", "com.google.android.gsf", 20010053, 899L));
        ContentProviderHolder hRemRace = GmsProviderRuntime.acquire("auth.remrace", true);
        var bRemRace = tx.bindings.get(tx.bindings.size() - 1);
        final var remRaceInHandle = new java.util.concurrent.CountDownLatch(1);
        final var remRaceRelease = new java.util.concurrent.CountDownLatch(1);
        bRemRace.onHandle = () -> {
            bRemRace.onHandle = null;
            remRaceInHandle.countDown();
            try { remRaceRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            bRemRace.failCloseError = new OutOfMemoryError("in-flight handle OOM");
            throw new IllegalStateException("in-flight handle died");
        };
        final Throwable[] remRaceRefErr = new Throwable[1];
        Thread remRaceRefThread = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRemRace.connection, 1, 0); }
            catch (Throwable e) { remRaceRefErr[0] = e; }
        });
        remRaceRefThread.setDaemon(true);
        remRaceRefThread.start();
        check(remRaceInHandle.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d13 ref entered handle");
        final Throwable[] remRaceRemErr = new Throwable[1];
        final boolean[] remRaceRemOk = {false};
        Thread remRaceRemThread = new Thread(() -> {
            try { remRaceRemOk[0] = GmsProviderRuntime.remove(hRemRace.connection, true); }
            catch (Throwable e) { remRaceRemErr[0] = e; }
        });
        remRaceRemThread.setDaemon(true);
        remRaceRemThread.start();
        long rrSpins = 0;
        while (remRaceRemThread.getState() != Thread.State.WAITING && remRaceRemThread.getState() != Thread.State.BLOCKED
                && remRaceRemThread.isAlive() && ++rrSpins < 5_000_000L) {
            Thread.yield();
        }
        boolean remWaitedBeforeRelease = remRaceRemThread.isAlive();
        remRaceRelease.countDown();
        remRaceRefThread.join(3000);
        remRaceRemThread.join(3000);
        int opensBeforeRemRaceAcq = tx.opens;
        boolean remRaceBlockedAcq = false;
        try {
            GmsProviderRuntime.acquire("auth.remrace", true);
        } catch (OutOfMemoryError expected) {
            remRaceBlockedAcq = true;
        }
        check(remWaitedBeforeRelease && !remRaceRemOk[0] && remRaceRemErr[0] instanceof OutOfMemoryError
                && remRaceBlockedAcq && tx.opens == opensBeforeRemRaceAcq,
                "15d13 remove() waited for in-flight handle OOM and retained retryable ownership");
        bRemRace.failCloseError = null;
        check(GmsProviderRuntime.died(hRemRace.connection), "15d13 died() recovered cleanly after OOM cleared");
        ContentProviderHolder hRemRaceRec = GmsProviderRuntime.acquire("auth.remrace", true);
        check(hRemRaceRec != null && tx.opens == opensBeforeRemRaceAcq + 1, "15d13 reopened cleanly");
        check(GmsProviderRuntime.remove(hRemRaceRec.connection, true), "15d13 release hRemRaceRec");

        // 15d14. Codex A3: Two concurrent healthy reusers finishing handle() sequentially MUST BOTH commit cleanly
        // without ping-ponging waitedForRef into Provider reuse contention.
        ContentProviderHolder hPair = GmsProviderRuntime.acquire("auth.other", true);
        var bPair = tx.bindings.get(tx.bindings.size() - 1);
        final var pairAPaused = new java.util.concurrent.CountDownLatch(1);
        final var pairAResume = new java.util.concurrent.CountDownLatch(1);
        final var pairBInHandle = new java.util.concurrent.CountDownLatch(1);
        final var pairBRelease = new java.util.concurrent.CountDownLatch(1);
        final Thread[] pairARef = new Thread[1];
        final Thread[] pairBRef = new Thread[1];
        final int[] pairARes = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == pairARef[0] && ++pairARes[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                pairAPaused.countDown();
                try { pairAResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final ContentProviderHolder[] pairHolders = new ContentProviderHolder[2];
        final Throwable[] pairErrs = new Throwable[2];
        Thread pairA = new Thread(() -> {
            try { pairHolders[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { pairErrs[0] = e; }
            finally { pairBRelease.countDown(); }
        });
        pairARef[0] = pairA;
        pairA.setDaemon(true);
        pairA.start();
        check(pairAPaused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d14 Reuser A paused before commit lock");
        bPair.onHandle = () -> {
            if (Thread.currentThread() == pairBRef[0]) {
                bPair.onHandle = null;
                pairBInHandle.countDown();
                try { pairBRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        Thread pairB = new Thread(() -> {
            try { pairHolders[1] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { pairErrs[1] = e; }
        });
        pairBRef[0] = pairB;
        pairB.setDaemon(true);
        pairB.start();
        check(pairBInHandle.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d14 Reuser B inside handle");
        pairAResume.countDown();
        long pSpins = 0;
        while (pairA.getState() != Thread.State.WAITING && pairA.isAlive() && ++pSpins < 5_000_000L) {
            Thread.yield();
        }
        pairBRelease.countDown();
        pairA.join(3000);
        pairB.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(pairErrs[0] == null && pairErrs[1] == null
                && pairHolders[0] != null && pairHolders[1] != null
                && pairHolders[0].connection == hPair.connection && pairHolders[1].connection == hPair.connection,
                "15d14 two concurrent healthy reusers both committed without ping-pong contention");
        check(GmsProviderRuntime.remove(pairHolders[0].connection, true), "15d14 release pairA");
        check(GmsProviderRuntime.remove(pairHolders[1].connection, true), "15d14 release pairB");
        check(GmsProviderRuntime.remove(hPair.connection, true), "15d14 release hPair");

        // 15g1. Codex A2: OFF-period session() M4-03 disabled IllegalStateException flipped back to ON before catch
        // MUST NOT evict an existing healthy live lease or break caller 1's ref(-1,+1) release conversion.
        GmsM403Runtime.otherM403Enabled = false;
        ContentProviderHolder hA2 = GmsProviderRuntime.acquire("auth.other", true);
        var bA2 = tx.bindings.get(tx.bindings.size() - 1);
        int opensBeforeA2 = tx.opens;
        GmsM403Runtime.onBeforeSession = () -> {
            GmsM403Runtime.onBeforeSession = null;
            GmsM403Flags.contentEnabled = false;
        };
        GmsM403Runtime.onAfterSessionThrow = () -> {
            GmsM403Runtime.onAfterSessionThrow = null;
            GmsM403Flags.contentEnabled = true;
        };
        boolean a2ThrewIse = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true, GmsProviderDirectory.map.get("auth.other"));
        } catch (IllegalStateException expected) {
            a2ThrewIse = "M4-03 disabled".equals(expected.getMessage());
        } finally {
            GmsM403Runtime.onBeforeSession = null;
            GmsM403Runtime.onAfterSessionThrow = null;
            GmsM403Flags.contentEnabled = true;
            GmsM403Runtime.otherM403Enabled = true;
        }
        check(a2ThrewIse, "15g1 OFF->ON session threw M4-03 disabled");
        check(bA2.alive && bA2.closes == 0, "15g1 OFF->ON session M4-03 disabled did NOT evict live lease");
        ContentProviderHolder hA2Reuse = GmsProviderRuntime.acquire("auth.other", true);
        check(hA2Reuse != null && hA2Reuse.connection == hA2.connection && tx.opens == opensBeforeA2,
                "15g1 healthy lease still reused after OFF->ON session rejection");
        check(GmsProviderRuntime.remove(hA2Reuse.connection, true), "15g1 release reuse");
        check(GmsProviderRuntime.ref(hA2.connection, -1, 1), "15g1 caller 1 release conversion still works");
        check(GmsProviderRuntime.remove(hA2.connection, false), "15g1 release hA2");

        // 15g2. GLM #1: Transient BMS IllegalStateException in precheck or post-reuse owner check
        // MUST NOT evict an existing healthy live lease.
        ContentProviderHolder hG1 = GmsProviderRuntime.acquire("auth.other", true);
        var bG1 = tx.bindings.get(tx.bindings.size() - 1);
        int opensBeforeG1 = tx.opens;
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            throw new IllegalStateException("transient bms precheck unavailable");
        };
        boolean g1PreThrew = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true, GmsProviderDirectory.map.get("auth.other"));
        } catch (IllegalStateException expected) {
            g1PreThrew = true;
        }
        check(g1PreThrew && bG1.alive && bG1.closes == 0,
                "15g2 transient precheck BMS ISE did NOT evict live lease");
        final int[] g1ResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++g1ResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                throw new IllegalStateException("transient bms post-reuse unavailable");
            }
        };
        boolean g1PostThrew = false;
        try {
            GmsProviderRuntime.acquire("auth.other", true);
        } catch (IllegalStateException expected) {
            g1PostThrew = true;
        } finally {
            GmsProviderDirectory.onAfterResolve = null;
        }
        check(g1PostThrew && bG1.alive && bG1.closes == 0,
                "15g2 transient post-reuse BMS ISE did NOT evict live lease");
        ContentProviderHolder hG1Reuse = GmsProviderRuntime.acquire("auth.other", true);
        check(hG1Reuse != null && hG1Reuse.connection == hG1.connection && tx.opens == opensBeforeG1,
                "15g2 healthy lease still reused after transient precheck/post-reuse BMS ISE");
        check(GmsProviderRuntime.remove(hG1Reuse.connection, true), "15g2 release reuse");
        check(GmsProviderRuntime.remove(hG1.connection, true), "15g2 release hG1");

        // 15g3. Codex A2: Transient BMS IllegalStateException triggered BEFORE catalogue.isCurrent() inside reuse
        // MUST NOT cause Lease.handle() to close caller 1's healthy live lease.
        ContentProviderHolder hG3 = GmsProviderRuntime.acquire("auth.other", true);
        var bG3 = tx.bindings.get(tx.bindings.size() - 1);
        int opensBeforeG3 = tx.opens;
        bG3.onIsAlive = () -> {
            bG3.onIsAlive = null;
            GmsProviderDirectory.onRequireEnabled = () -> {
                GmsProviderDirectory.onRequireEnabled = null;
                throw new IllegalStateException("transient bms inside reuse");
            };
        };
        boolean g3Threw = false;
        try {
            GmsProviderRuntime.acquire("auth.other", false);
        } catch (IllegalStateException expected) {
            g3Threw = true;
        } finally {
            GmsProviderDirectory.onRequireEnabled = null;
        }
        check(g3Threw, "15g3 transient BMS ISE during reuse rejected caller 2");
        check(bG3.alive && bG3.closes == 0 && tx.opens == opensBeforeG3,
                "15g3 transient BMS ISE during reuse isCurrent did NOT kill caller 1's live lease");
        check(GmsProviderRuntime.remove(hG3.connection, true), "15g3 release hG3");

        // 15d8. Codex A3: Cross-generation acquire paused during owner recheck while old-gen ref(+1,0) fails cleanly
        // MUST NOT delete old-gen's cleanly closed token from connections (preserving main ref(-1,+1) release conversion).
        var oldGenD8 = makeResolved("auth.other", "com.google.android.gsf", 20010053, 810L);
        var newGenD8 = makeResolved("auth.other", "com.google.android.gsf", 20010053, 820L);
        var savedD8 = GmsProviderDirectory.map.put("auth.other", oldGenD8);
        ContentProviderHolder hOldD8 = GmsProviderRuntime.acquire("auth.other", true);
        GmsProviderDirectory.map.put("auth.other", newGenD8);
        final var d8Paused = new java.util.concurrent.CountDownLatch(1);
        final var d8Resume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] d8ThreadRef = new Thread[1];
        final int[] d8ResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == d8ThreadRef[0] && ++d8ResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                d8Paused.countDown();
                try { d8Resume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final ContentProviderHolder[] hNewD8 = new ContentProviderHolder[1];
        final Throwable[] d8Err = new Throwable[1];
        Thread d8Thread = new Thread(() -> {
            try { hNewD8[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { d8Err[0] = e; }
        });
        d8ThreadRef[0] = d8Thread;
        d8Thread.setDaemon(true);
        d8Thread.start();
        check(d8Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d8 new-gen paused before retireConnectionIfOnAndSeq");
        GmsM403Flags.contentEnabled = false;
        denied(() -> GmsProviderRuntime.ref(hOldD8.connection, 1, 0), "15d8 old-gen OFF ref(+1,0) cleanly closes lease");
        GmsM403Flags.contentEnabled = true;
        d8Resume.countDown();
        d8Thread.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(d8Err[0] == null && hNewD8[0] != null && hNewD8[0].connection != hOldD8.connection,
                "15d8 new-gen acquired fresh lease");
        check(GmsProviderRuntime.ref(hOldD8.connection, -1, 1),
                "15d8 old-gen cleanly closed token still allows ref(-1,+1) after cross-gen acquire");
        check(GmsProviderRuntime.remove(hOldD8.connection, false), "15d8 release hOldD8");
        check(GmsProviderRuntime.remove(hNewD8[0].connection, true), "15d8 release hNewD8");
        GmsProviderDirectory.map.put("auth.other", savedD8);

        // 15d9. Codex A1: When leaseClosed==true and activeHandleChecks>0 (unpublished close result from T1),
        // concurrent acquire() MUST wait for T1 to finish publishing closeUncertain before cold-opening.
        ContentProviderHolder hD9 = GmsProviderRuntime.acquire("auth.other", true);
        var bD9 = tx.bindings.get(tx.bindings.size() - 1);
        bD9.failClose = true;
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            var byAuthField = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            byAuthField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var byAuthMap = (java.util.Map<String, Object>) byAuthField.get(null);
            Object cObj = connMap.get(hD9.connection);
            var fLeaseClosed = cObj.getClass().getDeclaredField("leaseClosed");
            fLeaseClosed.setAccessible(true);
            var fCloseUncertain = cObj.getClass().getDeclaredField("closeUncertain");
            fCloseUncertain.setAccessible(true);
            var fActiveChecks = cObj.getClass().getDeclaredField("activeHandleChecks");
            fActiveChecks.setAccessible(true);
            synchronized (connMap) {
                byAuthMap.remove("auth.other");
                fLeaseClosed.setBoolean(cObj, true);
                fActiveChecks.setInt(cObj, 1);
            }
            int opensBeforeD9 = tx.opens;
            final boolean[] dupOpenedD9 = {false};
            tx.onOpen = () -> dupOpenedD9[0] = true;
            final Throwable[] d9Err = new Throwable[1];
            final ContentProviderHolder[] d9Res = new ContentProviderHolder[1];
            Thread d9Thread = new Thread(() -> {
                try { d9Res[0] = GmsProviderRuntime.acquire("auth.other", true); }
                catch (Throwable e) { d9Err[0] = e; }
            });
            d9Thread.setDaemon(true);
            d9Thread.start();
            long spins = 0;
            while (d9Thread.getState() != Thread.State.WAITING && !dupOpenedD9[0] && d9Thread.isAlive() && ++spins < 5_000_000L) {
                Thread.yield();
            }
            synchronized (connMap) {
                fCloseUncertain.setBoolean(cObj, true);
                fActiveChecks.setInt(cObj, 0);
                connMap.notifyAll();
            }
            d9Thread.join(3000);
            tx.onOpen = null;
            check(!dupOpenedD9[0] && tx.opens == opensBeforeD9 && d9Res[0] == null && d9Err[0] instanceof IllegalStateException,
                    "15d9 acquire waited for unpublished close result and opened zero duplicate binding");
            if (d9Res[0] != null) GmsProviderRuntime.remove(d9Res[0].connection, true);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        } finally {
            tx.onOpen = null;
            bD9.failClose = false;
            GmsProviderRuntime.died(hD9.connection);
        }

        // 15d3e. Codex R5 self-review Finding #1 (1a + 3b): Single-holder OFF ref(+1,0) MUST set leaseClosed=true
        // BEFORE releasing lock to call lease.close(), so a concurrent OFF->ON acquire() waits on hasClosingHandleCheck()
        // and opens ZERO duplicate binding when close() fails with Error (and recovers once Error clears).
        GmsProviderDirectory.map.put("auth.soleoffrace", makeResolved("auth.soleoffrace", "com.google.android.gsf", 20010053, 879L));
        ContentProviderHolder hSoleRace = GmsProviderRuntime.acquire("auth.soleoffrace", true);
        var bSoleRace = tx.bindings.get(tx.bindings.size() - 1);
        final var soleCloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var soleCloseRelease = new java.util.concurrent.CountDownLatch(1);
        bSoleRace.onClose = () -> {
            bSoleRace.onClose = null;
            soleCloseEntered.countDown();
            try { soleCloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            bSoleRace.failCloseError = new OutOfMemoryError("15d3e persistent close OOM");
            throw new OutOfMemoryError("15d3e mid-close OOM");
        };
        GmsM403Flags.contentEnabled = false;
        final Throwable[] soleRaceRefErr = new Throwable[1];
        Thread soleRaceRefT = new Thread(() -> {
            try { GmsProviderRuntime.ref(hSoleRace.connection, 1, 0); }
            catch (Throwable t) { soleRaceRefErr[0] = t; }
        });
        soleRaceRefT.setDaemon(true);
        soleRaceRefT.start();
        check(soleCloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d3e single-holder OFF ref entered close()");
        int opensBeforeSoleRace = tx.opens;
        GmsM403Flags.contentEnabled = true;
        final ContentProviderHolder[] soleRaceAcqHolder = new ContentProviderHolder[1];
        final Throwable[] soleRaceAcqErr = new Throwable[1];
        Thread soleRaceAcqT = new Thread(() -> {
            try { soleRaceAcqHolder[0] = GmsProviderRuntime.acquire("auth.soleoffrace", true); }
            catch (Throwable t) { soleRaceAcqErr[0] = t; }
        });
        soleRaceAcqT.setDaemon(true);
        soleRaceAcqT.start();
        long srSpins = 0;
        while (soleRaceAcqT.getState() != Thread.State.WAITING && soleRaceAcqT.isAlive() && ++srSpins < 5_000_000L) {
            Thread.yield();
        }
        boolean acqWaitedDuringSoleClose = soleRaceAcqT.isAlive() && soleRaceAcqT.getState() == Thread.State.WAITING;
        soleCloseRelease.countDown();
        soleRaceRefT.join(3000);
        soleRaceAcqT.join(3000);
        check(acqWaitedDuringSoleClose && soleRaceRefErr[0] instanceof SecurityException
                        && soleRaceAcqHolder[0] == null && soleRaceAcqErr[0] instanceof OutOfMemoryError
                        && tx.opens == opensBeforeSoleRace,
                "15d3e concurrent OFF->ON acquire waited during single-holder OFF close and opened zero duplicate binding");
        bSoleRace.failCloseError = null;
        check(GmsProviderRuntime.died(hSoleRace.connection), "15d3e died() completed retry close after OOM cleared");
        ContentProviderHolder hSoleRaceRec = GmsProviderRuntime.acquire("auth.soleoffrace", true);
        check(hSoleRaceRec != null && tx.opens == opensBeforeSoleRace + 1, "15d3e reopened cleanly after died()");
        check(GmsProviderRuntime.remove(hSoleRaceRec.connection, true), "15d3e release hSoleRaceRec");

        // 16. Directory absent in public acquire evicts stale cached lease; unrelated catalogue snapshot drift
        // (SecurityException from GmsProviderDirectory.resolve() / requireSnapshotCurrent()) rejects caller 2
        // WITHOUT evicting caller 1's healthy live lease (Codex A1).
        ContentProviderHolder hDir1 = GmsProviderRuntime.acquire("auth.other", true);
        var bDir1 = tx.bindings.get(tx.bindings.size() - 1);
        var savedResolved = GmsProviderDirectory.map.remove("auth.other");
        check(GmsProviderRuntime.acquire("auth.other", true) == null, "absent directory returns null");
        check(!bDir1.alive && bDir1.closes >= 1, "absent directory evicted stale cached lease");
        GmsProviderDirectory.map.put("auth.other", savedResolved);

        ContentProviderHolder hDir2 = GmsProviderRuntime.acquire("auth.other", true);
        var bDir2 = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.resolveFailure = new SecurityException("Catalogue membership changed");
        denied(() -> GmsProviderRuntime.acquire("auth.other", true), "directory snapshot drift propagates in 2-arg acquire");
        GmsProviderDirectory.resolveFailure = null;
        check(bDir2.alive && bDir2.closes == 0, "16b unrelated catalogue drift in 2-arg resolve() did NOT evict caller 1's live lease");

        // 16b. R2 + Decision 2b: Unrelated package catalogue membership drift MUST retry snapshot at most once,
        // NEVER evict/close a healthy binding, and NEVER affect ref(+1,0) (zero resolve()/trust calls in ref).
        final int[] driftResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++driftResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                throw new SecurityException("Catalogue membership changed");
            }
        };
        ContentProviderHolder hDriftOk = GmsProviderRuntime.acquire("auth.other", true);
        GmsProviderDirectory.onAfterResolve = null;
        check(hDriftOk != null && hDriftOk.connection == hDir2.connection && bDir2.alive && bDir2.closes == 0,
                "16b-1 single unrelated catalogue drift retried snapshot once and reused healthy lease");
        check(GmsProviderRuntime.remove(hDriftOk.connection, true), "16b-1 release hDriftOk");

        final int[] drift2Count = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            int n = ++drift2Count[0];
            if (n == 2 || n == 3) {
                throw new SecurityException("Catalogue membership changed");
            }
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "16b-2 two consecutive unrelated catalogue drifts in reuse rejected caller 2");
        GmsProviderDirectory.onAfterResolve = null;
        check(bDir2.alive && bDir2.closes == 0,
                "16b-2 two consecutive unrelated catalogue drifts in reuse did NOT evict caller 1's live lease");

        // 16b-3: top-level acquire() 1 transient drift retries once and succeeds; 2 consecutive drifts reject without evicting.
        final int[] topDrift1 = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++topDrift1[0] == 1) {
                GmsProviderDirectory.onAfterResolve = null;
                throw new SecurityException("Catalogue membership/enable changed");
            }
        };
        ContentProviderHolder hTopDriftOk = GmsProviderRuntime.acquire("auth.other", true);
        GmsProviderDirectory.onAfterResolve = null;
        check(hTopDriftOk != null && hTopDriftOk.connection == hDir2.connection && bDir2.alive && bDir2.closes == 0,
                "16b-3 top-level acquire retried single unrelated drift and reused healthy lease");
        check(GmsProviderRuntime.remove(hTopDriftOk.connection, true), "16b-3 release hTopDriftOk");
        final int[] topDrift2 = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++topDrift2[0] <= 2) throw new SecurityException("Catalogue membership changed");
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "16b-3 two consecutive top-level drifts rejected");
        GmsProviderDirectory.onAfterResolve = null;
        check(bDir2.alive && bDir2.closes == 0,
                "16b-3 two consecutive top-level drifts did NOT evict healthy lease");

        // 16b-4 (R2 + R4 + R5 + Decision 2b): ref(+1,0) MUST NOT call GmsProviderDirectory.resolve() or
        // GmsPackageTrust.provider() (matches main), so unrelated catalogue drift (R2), authority collision (R4),
        // and cross-UID trust revocation (R5) all allow ref(+1,0) to succeed cleanly with alive=true, closes=0.
        GmsProviderDirectory.onAfterResolve = () -> {
            throw new SecurityException("Catalogue membership changed");
        };
        boolean refDriftOk = GmsProviderRuntime.ref(hDir2.connection, 1, 0);
        GmsProviderDirectory.onAfterResolve = null;
        check(refDriftOk && bDir2.alive && bDir2.closes == 0,
                "16b-4 ref(+1,0) ignored unrelated catalogue drift and preserved healthy lease (Decision 2b)");
        check(GmsProviderRuntime.remove(hDir2.connection, true), "16b-4 release drift ref");
        // R4: authority collision in directory MUST NOT reject positive ref(+1,0) (2b matches main).
        GmsProviderDirectory.collisionAuthorities.add("auth.other");
        boolean refCollOk = false;
        try {
            refCollOk = GmsProviderRuntime.ref(hDir2.connection, 1, 0);
        } catch (SecurityException ignored) {
            refCollOk = false;
        } finally {
            GmsProviderDirectory.collisionAuthorities.remove("auth.other");
        }
        check(refCollOk && bDir2.alive && bDir2.closes == 0,
                "16b-4 R4 authority collision did NOT reject positive ref(+1,0) (Decision 2b)");
        check(GmsProviderRuntime.remove(hDir2.connection, true), "16b-4 release R4 ref");
        // R5: cross-UID trust revocation MUST NOT reject positive ref(+1,0) (2b matches main; acquire/Endpoint enforce).
        GmsPackageTrust.allowProvider = false;
        boolean refTrustOk = false;
        try {
            refTrustOk = GmsProviderRuntime.ref(hDir2.connection, 1, 0);
        } catch (SecurityException ignored) {
            refTrustOk = false;
        } finally {
            GmsPackageTrust.allowProvider = true;
        }
        check(refTrustOk && bDir2.alive && bDir2.closes == 0,
                "16b-4 R5 cross-UID trust revocation did NOT reject positive ref(+1,0) (Decision 2b)");
        check(GmsProviderRuntime.remove(hDir2.connection, true), "16b-4 release R5 ref");
        check(GmsProviderRuntime.remove(hDir2.connection, true), "16b release hDir2");

        // 15d15. Decision 3b: 3-thread race: T1 in ref() Lease.handle() hits persistent OOM on close,
        // T2 remove() sets retiring=true and waits on activeHandleChecks==0, T3 acquire() arrives while
        // retiring=true && activeHandleChecks==1 -> T3 MUST wait via hasClosingHandleCheck and open ZERO duplicate;
        // once OOM clears, died() completes close and authority recovers cleanly.
        GmsProviderDirectory.map.put("auth.retacq", makeResolved("auth.retacq", "com.google.android.gsf", 20010053, 901L));
        ContentProviderHolder hRetAcq = GmsProviderRuntime.acquire("auth.retacq", true);
        var bRetAcq = tx.bindings.get(tx.bindings.size() - 1);
        final var retAcqInHandle = new java.util.concurrent.CountDownLatch(1);
        final var retAcqRelease = new java.util.concurrent.CountDownLatch(1);
        bRetAcq.onHandle = () -> {
            bRetAcq.onHandle = null;
            retAcqInHandle.countDown();
            try { retAcqRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            bRetAcq.failCloseError = new OutOfMemoryError("retacq OOM");
            throw new IllegalStateException("retacq handle died");
        };
        final Throwable[] retAcqT1Err = new Throwable[1];
        Thread retAcqT1 = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRetAcq.connection, 1, 0); }
            catch (Throwable e) { retAcqT1Err[0] = e; }
        });
        retAcqT1.setDaemon(true);
        retAcqT1.start();
        check(retAcqInHandle.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d15 T1 entered handle");
        final Throwable[] retAcqT2Err = new Throwable[1];
        Thread retAcqT2 = new Thread(() -> {
            try { GmsProviderRuntime.remove(hRetAcq.connection, true); }
            catch (Throwable e) { retAcqT2Err[0] = e; }
        });
        retAcqT2.setDaemon(true);
        retAcqT2.start();
        long raSpins2 = 0;
        while (retAcqT2.getState() != Thread.State.WAITING && retAcqT2.isAlive() && ++raSpins2 < 5_000_000L) {
            Thread.yield();
        }
        check(retAcqT2.getState() == Thread.State.WAITING, "15d15 T2 waiting on activeHandleChecks==0");
        int opensBeforeRetAcq = tx.opens;
        final Throwable[] retAcqT3Err = new Throwable[1];
        final ContentProviderHolder[] retAcqT3Holder = new ContentProviderHolder[1];
        Thread retAcqT3 = new Thread(() -> {
            try { retAcqT3Holder[0] = GmsProviderRuntime.acquire("auth.retacq", true); }
            catch (Throwable e) { retAcqT3Err[0] = e; }
        });
        retAcqT3.setDaemon(true);
        retAcqT3.start();
        long raSpins3 = 0;
        while (retAcqT3.getState() != Thread.State.WAITING && retAcqT3.isAlive() && ++raSpins3 < 5_000_000L) {
            Thread.yield();
        }
        check(retAcqT3.isAlive() && retAcqT3.getState() == Thread.State.WAITING,
                "15d15 acquire waited on retiring+activeHandleChecks before T1 released");
        retAcqRelease.countDown();
        retAcqT1.join(3000);
        retAcqT2.join(3000);
        retAcqT3.join(3000);
        boolean retAcqFollowupBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.retacq", true);
        } catch (OutOfMemoryError expected) {
            retAcqFollowupBlocked = true;
        }
        check(retAcqT1Err[0] != null && retAcqT2Err[0] instanceof OutOfMemoryError
                && (retAcqT3Err[0] instanceof OutOfMemoryError || retAcqT3Err[0] instanceof IllegalStateException)
                && retAcqT3Holder[0] == null
                && tx.opens == opensBeforeRetAcq && retAcqFollowupBlocked,
                "15d15 retiring+activeHandleChecks blocked T3 until closeUncertain published with zero duplicate open");
        bRetAcq.failCloseError = null;
        check(GmsProviderRuntime.died(hRetAcq.connection), "15d15 died() completed close after OOM cleared");
        ContentProviderHolder hRetAcqRec = GmsProviderRuntime.acquire("auth.retacq", true);
        check(hRetAcqRec != null && tx.opens == opensBeforeRetAcq + 1, "15d15 reopened cleanly");
        check(GmsProviderRuntime.remove(hRetAcqRec.connection, true), "15d15 release hRetAcqRec");

        // 15d16. Codex A2 / GLM #3: 12 concurrent healthy ref(+1,0) threads on the same token MUST ALL succeed
        // with zero false ISE (handleCommitWaiters drains activeHandleChecks monotonically without cap).
        ContentProviderHolder hManyRef = GmsProviderRuntime.acquire("auth.other", true);
        var bManyRef = tx.bindings.get(tx.bindings.size() - 1);
        final int manyCount = 12;
        final var manyFirstEntered = new java.util.concurrent.CountDownLatch(1);
        final var manyAllActive = new java.util.concurrent.CountDownLatch(1);
        final var stepEntered = new java.util.concurrent.CountDownLatch[manyCount];
        final var stepRelease = new java.util.concurrent.CountDownLatch[manyCount];
        for (int i = 0; i < manyCount; i++) {
            stepEntered[i] = new java.util.concurrent.CountDownLatch(1);
            stepRelease[i] = new java.util.concurrent.CountDownLatch(1);
        }
        final int[] handleOrder = {0};
        bManyRef.onHandle = () -> {
            int ord = handleOrder[0]++;
            if (ord == 0) {
                manyFirstEntered.countDown();
                try { manyAllActive.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (ord < manyCount) {
                stepEntered[ord].countDown();
                try { stepRelease[ord].await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final boolean[] manyOk = new boolean[manyCount];
        final Throwable[] manyErr = new Throwable[manyCount];
        Thread[] manyThreads = new Thread[manyCount];
        for (int i = 0; i < manyCount; i++) {
            final int idx = i;
            manyThreads[i] = new Thread(() -> {
                try { manyOk[idx] = GmsProviderRuntime.ref(hManyRef.connection, 1, 0); }
                catch (Throwable e) { manyErr[idx] = e; }
            });
            manyThreads[i].setDaemon(true);
        }
        manyThreads[0].start();
        check(manyFirstEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d16 first ref entered handle");
        for (int i = 1; i < manyCount; i++) manyThreads[i].start();
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hManyRef.connection);
            var fActive = cObj.getClass().getDeclaredField("activeHandleChecks");
            fActive.setAccessible(true);
            long spins = 0;
            int curActive = 0;
            while (curActive < manyCount && ++spins < 5_000_000L) {
                synchronized (connMap) { curActive = (Integer) fActive.get(cObj); }
                if (curActive < manyCount) Thread.yield();
            }
            check(curActive == manyCount, "15d16 all 12 threads entered activeHandleChecks");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        manyAllActive.countDown();
        for (int step = 1; step < manyCount; step++) {
            check(stepEntered[step].await(3, java.util.concurrent.TimeUnit.SECONDS), "15d16 step entered " + step);
            long wSpins = 0;
            while (manyThreads[0].isAlive() && manyThreads[0].getState() != Thread.State.WAITING && ++wSpins < 5_000_000L) {
                Thread.yield();
            }
            stepRelease[step].countDown();
        }
        bManyRef.onHandle = null;
        int manyPassed = 0;
        for (int i = 0; i < manyCount; i++) {
            manyThreads[i].join(3000);
            if (manyOk[i] && manyErr[i] == null) manyPassed++;
        }
        check(manyPassed == manyCount, "15d16 all 12 concurrent healthy ref(+1,0) threads succeeded with zero false ISE");
        for (int i = 0; i < manyCount + 1; i++) {
            check(GmsProviderRuntime.remove(hManyRef.connection, true), "15d16 release ref " + i);
        }
        check(bManyRef.closes == 1, "15d16 all 13 stable refs cleanly closed lease once");

        // 15d17. GLM #4: remove() setting retiring=true while doRetryClose is in flight MUST result in
        // doRetryClose removing the retired token upon clean close success (zero orphan in connections).
        GmsProviderDirectory.map.put("auth.retryrem", makeResolved("auth.retryrem", "com.google.android.gsf", 20010053, 902L));
        ContentProviderHolder hRetryRem = GmsProviderRuntime.acquire("auth.retryrem", true);
        var bRetryRem = tx.bindings.get(tx.bindings.size() - 1);
        bRetryRem.failClose = true;
        bRetryRem.onHandle = () -> {
            bRetryRem.onHandle = null;
            throw new IllegalStateException("trigger closeUncertain");
        };
        boolean retryRemRefFailed = false;
        try {
            GmsProviderRuntime.ref(hRetryRem.connection, 1, 0);
        } catch (IllegalStateException expected) {
            retryRemRefFailed = true;
        }
        check(retryRemRefFailed && bRetryRem.closes == 1, "15d17 initial ref close failure set closeUncertain");
        bRetryRem.failClose = false;
        final var rrCloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var rrCloseRelease = new java.util.concurrent.CountDownLatch(1);
        bRetryRem.onClose = () -> {
            bRetryRem.onClose = null;
            rrCloseEntered.countDown();
            try { rrCloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final ContentProviderHolder[] rrAcqHolder = new ContentProviderHolder[1];
        final Throwable[] rrAcqErr = new Throwable[1];
        Thread rrAcqThread = new Thread(() -> {
            try { rrAcqHolder[0] = GmsProviderRuntime.acquire("auth.retryrem", true); }
            catch (Throwable e) { rrAcqErr[0] = e; }
        });
        rrAcqThread.setDaemon(true);
        rrAcqThread.start();
        check(rrCloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d17 doRetryClose entered close()");
        boolean rrRemovePending = false;
        try {
            GmsProviderRuntime.remove(hRetryRem.connection, true);
        } catch (IllegalStateException expected) {
            rrRemovePending = expected.getMessage() != null && expected.getMessage().contains("Provider cleanup pending");
        }
        check(rrRemovePending, "15d17 concurrent remove() saw retryingClose and marked retiring=true");
        rrCloseRelease.countDown();
        rrAcqThread.join(3000);
        check(rrAcqErr[0] == null && rrAcqHolder[0] != null && rrAcqHolder[0].connection != hRetryRem.connection,
                "15d17 acquire succeeded after clean retry close");
        check(!GmsProviderRuntime.remove(hRetryRem.connection, true),
                "15d17 doRetryClose removed concurrently retired token with zero orphan");
        check(GmsProviderRuntime.remove(rrAcqHolder[0].connection, true), "15d17 release fresh binding");

        // 15c3. Codex A1: Cross-UID trust revoked WHILE reuse is waiting on activeHandleChecks>0 in pass 1
        // MUST be caught by GmsPackageTrust.provider() on pass-2 recheck (never commit stale trust).
        ContentProviderHolder hTrustWait = GmsProviderRuntime.acquire("auth.other", true);
        var bTrustWait = tx.bindings.get(tx.bindings.size() - 1);
        final var twRefEntered = new java.util.concurrent.CountDownLatch(1);
        final var twRefRelease = new java.util.concurrent.CountDownLatch(1);
        final var twReuseEnteredHandle = new java.util.concurrent.CountDownLatch(1);
        final Thread[] twReuseRef = new Thread[1];
        bTrustWait.onHandle = () -> {
            if (Thread.currentThread() == twReuseRef[0]) {
                twReuseEnteredHandle.countDown();
            } else {
                twRefEntered.countDown();
                try { twRefRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final ContentProviderHolder[] twReuseHolder = new ContentProviderHolder[1];
        final Throwable[] twReuseErr = new Throwable[1];
        final int[] twResCount = {0};
        final var twReuseReadyForPass1Lock = new java.util.concurrent.CountDownLatch(1);
        final var twReuseProceedLock = new java.util.concurrent.CountDownLatch(1);
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == twReuseRef[0] && ++twResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                twReuseReadyForPass1Lock.countDown();
                try { twReuseProceedLock.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        Thread twReuseThread = new Thread(() -> {
            try { twReuseHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { twReuseErr[0] = e; }
            finally { twRefRelease.countDown(); }
        });
        twReuseRef[0] = twReuseThread;
        twReuseThread.setDaemon(true);
        twReuseThread.start();
        check(twReuseReadyForPass1Lock.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c3 reuse finished pass-1 resolve");
        final boolean[] twRefOk = {false};
        Thread twRefThread = new Thread(() -> twRefOk[0] = GmsProviderRuntime.ref(hTrustWait.connection, 1, 0));
        twRefThread.setDaemon(true);
        twRefThread.start();
        check(twRefEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c3 healthy ref paused in handle");
        twReuseProceedLock.countDown();
        long twSpins = 0;
        while (twReuseThread.getState() != Thread.State.WAITING && twReuseThread.isAlive() && ++twSpins < 5_000_000L) {
            Thread.yield();
        }
        check(twReuseThread.getState() == Thread.State.WAITING, "15c3 reuse waiting on activeHandleChecks>0");
        GmsPackageTrust.allowProvider = false;
        twRefRelease.countDown();
        twRefThread.join(3000);
        twReuseThread.join(3000);
        GmsPackageTrust.allowProvider = true;
        bTrustWait.onHandle = null;
        GmsProviderDirectory.onAfterResolve = null;
        check(twRefOk[0] && twReuseHolder[0] == null && twReuseErr[0] instanceof SecurityException,
                "15c3 cross-UID trust revoked during activeHandleChecks wait rejected on pass-2 recheck");
        // bTrustWait was evicted by SecurityException on pass 2 (or clean up if still present)
        GmsProviderRuntime.remove(hTrustWait.connection, true);
        GmsProviderRuntime.remove(hTrustWait.connection, true);

        // 15d18. Codex A2: handleCommitWaiters MUST remain held across pass-2 off-lock BMS recheck so a newly
        // arriving healthy ref(+1,0) blocks at the gate instead of entering activeHandleChecks and causing retry/ISE.
        ContentProviderHolder hGate = GmsProviderRuntime.acquire("auth.other", true);
        var bGate = tx.bindings.get(tx.bindings.size() - 1);
        final var gateRef1Entered = new java.util.concurrent.CountDownLatch(1);
        final var gateRef1Release = new java.util.concurrent.CountDownLatch(1);
        final var gatePass1Ready = new java.util.concurrent.CountDownLatch(1);
        final var gatePass1Proceed = new java.util.concurrent.CountDownLatch(1);
        final var gatePass2Paused = new java.util.concurrent.CountDownLatch(1);
        final var gatePass2Release = new java.util.concurrent.CountDownLatch(1);
        final Thread[] gateReuseRef = new Thread[1];
        final Thread[] gateRef1Ref = new Thread[1];
        bGate.onHandle = () -> {
            if (Thread.currentThread() == gateRef1Ref[0]) {
                gateRef1Entered.countDown();
                try { gateRef1Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final int[] gateResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == gateReuseRef[0]) {
                int n = ++gateResCount[0];
                if (n == 2) {
                    gatePass1Ready.countDown();
                    try { gatePass1Proceed.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                } else if (n == 3) {
                    GmsProviderDirectory.onAfterResolve = null;
                    gatePass2Paused.countDown();
                    try { gatePass2Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                }
            }
        };
        final ContentProviderHolder[] gateReuseHolder = new ContentProviderHolder[1];
        final Throwable[] gateReuseErr = new Throwable[1];
        Thread gateReuseThread = new Thread(() -> {
            try { gateReuseHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { gateReuseErr[0] = e; }
            finally { gateRef1Release.countDown(); }
        });
        gateReuseRef[0] = gateReuseThread;
        gateReuseThread.setDaemon(true);
        gateReuseThread.start();
        check(gatePass1Ready.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d18 reuse paused before pass-1 lock");
        final boolean[] gateRef1Ok = {false};
        Thread gateRef1Thread = new Thread(() -> gateRef1Ok[0] = GmsProviderRuntime.ref(hGate.connection, 1, 0));
        gateRef1Ref[0] = gateRef1Thread;
        gateRef1Thread.setDaemon(true);
        gateRef1Thread.start();
        check(gateRef1Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d18 ref1 paused in handle");
        gatePass1Proceed.countDown();
        long gSpins1 = 0;
        while (gateReuseThread.getState() != Thread.State.WAITING && gateReuseThread.isAlive() && ++gSpins1 < 5_000_000L) {
            Thread.yield();
        }
        gateRef1Release.countDown();
        gateRef1Thread.join(3000);
        check(gatePass2Paused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d18 reuse paused in pass-2 off-lock BMS recheck");
        final boolean[] gateRef2Ok = {false};
        Thread gateRef2Thread = new Thread(() -> gateRef2Ok[0] = GmsProviderRuntime.ref(hGate.connection, 1, 0));
        gateRef2Thread.setDaemon(true);
        gateRef2Thread.start();
        long gSpins2 = 0;
        while (gateRef2Thread.getState() != Thread.State.WAITING && gateRef2Thread.isAlive() && ++gSpins2 < 5_000_000L) {
            Thread.yield();
        }
        check(gateRef2Thread.isAlive() && gateRef2Thread.getState() == Thread.State.WAITING,
                "15d18 healthy ref(+1,0) blocked at gate while reuse ran pass-2 BMS recheck");
        gatePass2Release.countDown();
        gateReuseThread.join(3000);
        gateRef2Thread.join(3000);
        bGate.onHandle = null;
        GmsProviderDirectory.onAfterResolve = null;
        check(gateRef1Ok[0] && gateRef2Ok[0] && gateReuseErr[0] == null && gateReuseHolder[0] != null
                && gateReuseHolder[0].connection == hGate.connection,
                "15d18 reuse committed cleanly on pass 2 and unblocked ref2");
        check(GmsProviderRuntime.remove(gateReuseHolder[0].connection, true), "15d18 release reuse");
        check(GmsProviderRuntime.remove(hGate.connection, true), "15d18 release ref1");
        check(GmsProviderRuntime.remove(hGate.connection, true), "15d18 release ref2");
        check(GmsProviderRuntime.remove(hGate.connection, true), "15d18 release hGate");

        // 15c4. Codex A1 + GLM #1: D2 reader thread EOF closes channel DURING off-lock BMS recheck
        // (after 1st lease.handle() succeeded, before commit lock). Final pre-commit lease.handle()
        // MUST catch !binding.isAlive(), reject committing the dead binder, open a fresh live binding,
        // and final remove() on the cleanly closed old token MUST NOT double-close (closes==1).
        ContentProviderHolder hEof = GmsProviderRuntime.acquire("auth.other", true);
        var bEof = tx.bindings.get(tx.bindings.size() - 1);
        final int[] eofResCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++eofResCount[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                bEof.alive = false;
            }
        };
        ContentProviderHolder hEofFresh = GmsProviderRuntime.acquire("auth.other", true);
        GmsProviderDirectory.onAfterResolve = null;
        check(hEofFresh != null && hEofFresh.connection != hEof.connection && bEof.closes == 1,
                "15c4 D2 EOF channel close during off-lock BMS recheck prevented committing dead binder");
        check(GmsProviderRuntime.remove(hEof.connection, true) && bEof.closes == 1,
                "15c4 remove() on cleanly closed token removed without double-closing");
        check(GmsProviderRuntime.remove(hEofFresh.connection, true), "15c4 release hEofFresh");

        // 15d19. Codex A2: Interrupted remove() waiting for activeHandleChecks==0 MUST wait uninterruptibly,
        // complete lease close & removal (zero leaked slot), and preserve thread interrupt flag.
        ContentProviderHolder hInt = GmsProviderRuntime.acquire("auth.other", true);
        var bInt = tx.bindings.get(tx.bindings.size() - 1);
        final var intRefEntered = new java.util.concurrent.CountDownLatch(1);
        final var intRefRelease = new java.util.concurrent.CountDownLatch(1);
        bInt.onHandle = () -> {
            bInt.onHandle = null;
            intRefEntered.countDown();
            try { intRefRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final boolean[] intRefOk = {false};
        Thread intRefThread = new Thread(() -> {
            try { intRefOk[0] = GmsProviderRuntime.ref(hInt.connection, 1, 0); }
            catch (IllegalStateException expected) { /* retired while in handle */ }
        });
        intRefThread.setDaemon(true);
        intRefThread.start();
        check(intRefEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d19 ref entered handle");
        final boolean[] intRemOk = {false};
        final boolean[] intRemFlagPreserved = {false};
        final Throwable[] intRemErr = new Throwable[1];
        Thread intRemThread = new Thread(() -> {
            try {
                intRemOk[0] = GmsProviderRuntime.remove(hInt.connection, true);
                intRemFlagPreserved[0] = Thread.currentThread().isInterrupted();
            } catch (Throwable e) {
                intRemErr[0] = e;
            }
        });
        intRemThread.setDaemon(true);
        intRemThread.start();
        long intSpins = 0;
        while (intRemThread.getState() != Thread.State.WAITING && intRemThread.isAlive() && ++intSpins < 5_000_000L) {
            Thread.yield();
        }
        check(intRemThread.getState() == Thread.State.WAITING, "15d19 remove waiting on activeHandleChecks==0");
        intRemThread.interrupt();
        intRefRelease.countDown();
        intRefThread.join(3000);
        intRemThread.join(3000);
        check(intRemErr[0] == null && intRemOk[0] && intRemFlagPreserved[0] && bInt.closes == 1
                && !GmsProviderRuntime.remove(hInt.connection, true),
                "15d19 interrupted remove() completed cleanup uninterruptibly and preserved interrupt flag");

        // 15d20. GLM #2: Cross-generation retire while a healthy ref(+1,0) is in flight on old-gen lease
        // MUST wait for activeHandleChecks==0 instead of busy-spinning into Provider reuse contention.
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 910L));
        ContentProviderHolder hOldGenRef = GmsProviderRuntime.acquire("auth.other", true);
        var bOldGenRef = tx.bindings.get(tx.bindings.size() - 1);
        final var cgRefEntered = new java.util.concurrent.CountDownLatch(1);
        final var cgRefRelease = new java.util.concurrent.CountDownLatch(1);
        bOldGenRef.onHandle = () -> {
            bOldGenRef.onHandle = null;
            cgRefEntered.countDown();
            try { cgRefRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final Throwable[] cgRefErr = new Throwable[1];
        Thread cgRefThread = new Thread(() -> {
            try { GmsProviderRuntime.ref(hOldGenRef.connection, 1, 0); }
            catch (Throwable e) { cgRefErr[0] = e; }
        });
        cgRefThread.setDaemon(true);
        cgRefThread.start();
        check(cgRefEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d20 old-gen ref entered handle");
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 911L));
        final ContentProviderHolder[] cgGen2Holder = new ContentProviderHolder[1];
        final Throwable[] cgGen2Err = new Throwable[1];
        Thread cgGen2Thread = new Thread(() -> {
            try { cgGen2Holder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { cgGen2Err[0] = e; }
        });
        cgGen2Thread.setDaemon(true);
        cgGen2Thread.start();
        long cgSpins = 0;
        while (cgGen2Thread.getState() != Thread.State.WAITING && cgGen2Thread.isAlive() && ++cgSpins < 5_000_000L) {
            Thread.yield();
        }
        check(cgGen2Thread.isAlive() && cgGen2Thread.getState() == Thread.State.WAITING,
                "15d20 cross-gen retire waited for in-flight ref(+1,0) instead of throwing reuse contention");
        cgRefRelease.countDown();
        cgRefThread.join(3000);
        cgGen2Thread.join(3000);
        check(cgGen2Err[0] == null && cgGen2Holder[0] != null && cgGen2Holder[0].connection != hOldGenRef.connection
                && bOldGenRef.closes == 1,
                "15d20 cross-gen acquire retired old-gen cleanly and opened gen2 binding");
        check(GmsProviderRuntime.remove(cgGen2Holder[0].connection, true), "15d20 release gen2");
        GmsProviderRuntime.remove(hOldGenRef.connection, true);
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 10L));

        // 15c5. Codex A1: Cross-UID trust revoked DURING final resolve() (after resolve returns same owner)
        // MUST be caught by GmsPackageTrust.provider() running AFTER resolve() before commit.
        ContentProviderHolder hTrustAfterRes = GmsProviderRuntime.acquire("auth.other", true);
        final int[] tarRes = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (++tarRes[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                GmsPackageTrust.allowProvider = false;
            }
        };
        denied(() -> GmsProviderRuntime.acquire("auth.other", true),
                "15c5 cross-UID trust revoked during final resolve() rejected before commit");
        GmsPackageTrust.allowProvider = true;
        GmsProviderDirectory.onAfterResolve = null;
        GmsProviderRuntime.remove(hTrustAfterRes.connection, true);

        // 15f4. Codex A4: OOM thrown BEFORE transport.open() (e.g. inside catalogue.resolve()/isCurrent())
        // MUST NOT park an irrecoverable authority sentinel; subsequent acquire() succeeds cleanly.
        GmsProviderDirectory.map.put("auth.preoom", makeResolved("auth.preoom", "com.google.android.gsf", 20010053, 920L));
        final int[] preOomCalls = {0};
        GmsProviderDirectory.onRequireEnabled = () -> {
            if (++preOomCalls[0] == 2) {
                GmsProviderDirectory.onRequireEnabled = null;
                throw new OutOfMemoryError("pre-open OOM in catalogue.resolve");
            }
        };
        boolean preOomThrown = false;
        try {
            GmsProviderRuntime.acquire("auth.preoom", true);
        } catch (OutOfMemoryError expected) {
            preOomThrown = true;
        }
        GmsProviderDirectory.onRequireEnabled = null;
        ContentProviderHolder hAfterPreOom = null;
        try {
            hAfterPreOom = GmsProviderRuntime.acquire("auth.preoom", true);
        } catch (IllegalStateException blocked) {
            hAfterPreOom = null;
        }
        check(preOomThrown && hAfterPreOom != null && hAfterPreOom.connection != null,
                "15f4 pre-transport.open() OOM did NOT park pending close");
        check(GmsProviderRuntime.remove(hAfterPreOom.connection, true), "15f4 release hAfterPreOom");

        // 15d21. GLM #1: A->B->A switch DURING retireConnectionIfOnAndSeq wait (with ONLY an in-flight ref,
        // NO A reuse advancing reuseSeq): post-wait requireAuthorityOwnerCurrent() MUST reject stale B without killing A.
        GmsProviderDirectory.Resolved swGenA = makeResolved("auth.other", "com.google.android.gsf", 20010053, 930L);
        GmsProviderDirectory.Resolved swGenB = makeResolved("auth.other", "com.google.android.gsf", 20010053, 931L);
        GmsProviderDirectory.map.put("auth.other", swGenA);
        ContentProviderHolder hSwBack = GmsProviderRuntime.acquire("auth.other", true);
        var bSwBack = tx.bindings.get(tx.bindings.size() - 1);
        final var swRefInHandle = new java.util.concurrent.CountDownLatch(1);
        final var swRefRelease = new java.util.concurrent.CountDownLatch(1);
        bSwBack.onHandle = () -> {
            bSwBack.onHandle = null;
            swRefInHandle.countDown();
            try { swRefRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final boolean[] swRefOk = {false};
        Thread swRefThread = new Thread(() -> swRefOk[0] = GmsProviderRuntime.ref(hSwBack.connection, 1, 0));
        swRefThread.setDaemon(true);
        swRefThread.start();
        check(swRefInHandle.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d21 ref entered handle");
        GmsProviderDirectory.map.put("auth.other", swGenB);
        final Throwable[] swBErr = new Throwable[1];
        Thread swBThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { swBErr[0] = e; }
        });
        swBThread.setDaemon(true);
        swBThread.start();
        long swSpins = 0;
        while (swBThread.getState() != Thread.State.WAITING && swBThread.isAlive() && ++swSpins < 5_000_000L) {
            Thread.yield();
        }
        check(swBThread.getState() == Thread.State.WAITING, "15d21 B waiting in retireConnectionIfOnAndSeq");
        // Switch authority BACK to A while B is waiting (no A reuse!).
        GmsProviderDirectory.map.put("auth.other", swGenA);
        swRefRelease.countDown();
        swRefThread.join(3000);
        swBThread.join(3000);
        check(swRefOk[0] && swBErr[0] instanceof SecurityException && bSwBack.alive && bSwBack.closes == 0,
                "15d21 A->B->A switch during retire wait (ref only, no A reuse) rejected stale B without killing A");
        check(GmsProviderRuntime.remove(hSwBack.connection, true), "15d21 release ref");
        check(GmsProviderRuntime.remove(hSwBack.connection, true), "15d21 release hSwBack");

        // 15d22. GLM #2: retireConnectionIfOnAndSeq MUST wait for parked refCommitWaiters>0 (even when
        // activeHandleChecks==0) so parked healthy ref(+1,0) threads finish committing cleanly.
        GmsProviderDirectory.map.put("auth.other", swGenA);
        ContentProviderHolder hRefPark = GmsProviderRuntime.acquire("auth.other", true);
        var bRefPark = tx.bindings.get(tx.bindings.size() - 1);
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hRefPark.connection);
            var fRefWaiters = cObj.getClass().getDeclaredField("refCommitWaiters");
            fRefWaiters.setAccessible(true);
            synchronized (connMap) { fRefWaiters.setInt(cObj, 1); }
            GmsProviderDirectory.map.put("auth.other", swGenB);
            final ContentProviderHolder[] rpBHolder = new ContentProviderHolder[1];
            final Throwable[] rpBErr = new Throwable[1];
            Thread rpBThread = new Thread(() -> {
                try { rpBHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
                catch (Throwable e) { rpBErr[0] = e; }
            });
            rpBThread.setDaemon(true);
            rpBThread.start();
            long rpSpins = 0;
            while (rpBThread.getState() != Thread.State.WAITING && rpBThread.isAlive() && ++rpSpins < 5_000_000L) {
                Thread.yield();
            }
            boolean rpWaited = rpBThread.isAlive() && rpBThread.getState() == Thread.State.WAITING;
            synchronized (connMap) { fRefWaiters.setInt(cObj, 0); connMap.notifyAll(); }
            rpBThread.join(3000);
            check(rpWaited && rpBErr[0] == null && rpBHolder[0] != null && rpBHolder[0].connection != hRefPark.connection,
                    "15d22 cross-gen retire waited for parked refCommitWaiters before retiring A");
            check(GmsProviderRuntime.remove(rpBHolder[0].connection, true), "15d22 release genB");
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
        GmsProviderRuntime.remove(hRefPark.connection, true);
        GmsProviderDirectory.map.put("auth.other", makeResolved("auth.other", "com.google.android.gsf", 20010053, 10L));

        // 15d23. GLM #3: Eviction helpers MUST NOT close a lease while a concurrent reuse holds activeReuses>0.
        ContentProviderHolder hEvReuse = GmsProviderRuntime.acquire("auth.other", true);
        var bEvReuse = tx.bindings.get(tx.bindings.size() - 1);
        final var evReusePaused = new java.util.concurrent.CountDownLatch(1);
        final var evReuseResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] evReuseRef = new Thread[1];
        final int[] evRes = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == evReuseRef[0] && ++evRes[0] == 2) {
                GmsProviderDirectory.onAfterResolve = null;
                evReusePaused.countDown();
                try { evReuseResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final ContentProviderHolder[] evReuseHolder = new ContentProviderHolder[1];
        final Throwable[] evReuseErr = new Throwable[1];
        Thread evReuseThread = new Thread(() -> {
            try { evReuseHolder[0] = GmsProviderRuntime.acquire("auth.other", true); }
            catch (Throwable e) { evReuseErr[0] = e; }
        });
        evReuseRef[0] = evReuseThread;
        evReuseThread.setDaemon(true);
        evReuseThread.start();
        check(evReusePaused.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d23 reuse paused with activeReuses==1");
        GmsPackageTrust.allowProvider = false;
        denied(() -> GmsProviderRuntime.acquire("auth.other", true), "15d23 concurrent precheck denied");
        boolean stillAliveDuringReuse = bEvReuse.alive && bEvReuse.closes == 0;
        GmsPackageTrust.allowProvider = true;
        evReuseResume.countDown();
        evReuseThread.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(stillAliveDuringReuse && evReuseErr[0] == null && evReuseHolder[0] != null
                && evReuseHolder[0].connection == hEvReuse.connection,
                "15d23 eviction skipped closing lease while concurrent reuse held activeReuses>0");
        check(GmsProviderRuntime.remove(evReuseHolder[0].connection, true), "15d23 release reuse");
        check(GmsProviderRuntime.remove(hEvReuse.connection, true), "15d23 release hEvReuse");

        // 15c6. Codex A2: Cold-start D2 EOF closing channel DURING pre-commit requireAuthorityOwnerCurrent()
        // MUST be caught by final cold lease.handle() before caching in connections/byAuthority.
        GmsProviderDirectory.map.put("auth.coldeof", makeResolved("auth.coldeof", "com.google.android.gsf", 20010053, 940L));
        final FakeBinding[] coldEofBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            coldEofBinding[0] = b;
            GmsProviderDirectory.onAfterResolve = () -> {
                GmsProviderDirectory.onAfterResolve = null;
                b.alive = false;
            };
        };
        ContentProviderHolder hColdEof = GmsProviderRuntime.acquire("auth.coldeof", true);
        GmsProviderDirectory.onAfterResolve = null;
        check(hColdEof == null && coldEofBinding[0] != null && coldEofBinding[0].closes == 1,
                "15c6 cold-start EOF during requireAuthorityOwnerCurrent did NOT cache dead lease");

        // 15f5. Codex A5: Post-open OOM inside client.acquire() where binding.close() SUCCEEDS cleanly
        // MUST NOT park a pending/irrecoverable sentinel or double-close; subsequent acquire() succeeds cleanly.
        GmsProviderDirectory.map.put("auth.postoomok", makeResolved("auth.postoomok", "com.google.android.gsf", 20010053, 941L));
        final FakeBinding[] postOomBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            postOomBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                throw new OutOfMemoryError("post-open OOM with clean close");
            };
        };
        boolean postOomThrown = false;
        try {
            GmsProviderRuntime.acquire("auth.postoomok", true);
        } catch (OutOfMemoryError expected) {
            postOomThrown = true;
        }
        ContentProviderHolder hAfterPostOom = null;
        try {
            hAfterPostOom = GmsProviderRuntime.acquire("auth.postoomok", true);
        } catch (IllegalStateException blocked) {
            hAfterPostOom = null;
        }
        check(postOomThrown && postOomBinding[0] != null && postOomBinding[0].closes == 1
                        && hAfterPostOom != null && hAfterPostOom.connection != null,
                "15f5 post-open OOM with clean binding.close() did NOT park pending close");
        check(GmsProviderRuntime.remove(hAfterPostOom.connection, true), "15f5 release hAfterPostOom");

        // 15c7. Codex A3: positive ref(+1,0) waiting on concurrent activeHandleChecks>0 MUST re-probe
        // c.lease.handle() after waking up so a channel EOF during the wait is rejected instead of committed.
        GmsProviderDirectory.map.put("auth.refeof", makeResolved("auth.refeof", "com.google.android.gsf", 20010053, 942L));
        ContentProviderHolder hRefEof = GmsProviderRuntime.acquire("auth.refeof", true);
        var bRefEof = tx.bindings.get(tx.bindings.size() - 1);
        final var ref1Entered = new java.util.concurrent.CountDownLatch(1);
        final var ref1Release = new java.util.concurrent.CountDownLatch(1);
        final var ref2Entered = new java.util.concurrent.CountDownLatch(1);
        final var ref2Release = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger refHandleSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefEof.onHandle = () -> {
            int n = refHandleSeq.incrementAndGet();
            if (n == 1) {
                ref1Entered.countDown();
                try { ref1Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                ref2Entered.countDown();
                try { ref2Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] ref1Err = new Throwable[1];
        final boolean[] ref1Ok = {false};
        Thread ref1T = new Thread(() -> {
            try { ref1Ok[0] = GmsProviderRuntime.ref(hRefEof.connection, 1, 0); }
            catch (Throwable t) { ref1Err[0] = t; }
        });
        ref1T.setDaemon(true);
        ref1T.start();
        check(ref1Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c7 ref1 entered handle");
        final boolean[] ref2Ok = {false};
        Thread ref2T = new Thread(() -> ref2Ok[0] = GmsProviderRuntime.ref(hRefEof.connection, 1, 0));
        ref2T.setDaemon(true);
        ref2T.start();
        long ref2BlockSpins = 0;
        while (ref2T.getState() != Thread.State.BLOCKED && ref2T.isAlive() && ++ref2BlockSpins < 5_000_000L) {
            Thread.yield();
        }
        check(ref2T.getState() == Thread.State.BLOCKED, "15c7 ref2 incremented activeHandleChecks and blocked on lease monitor");
        ref1Release.countDown();
        check(ref2Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c7 ref2 entered handle");
        long ref1WaitSpins = 0;
        while (ref1T.getState() != Thread.State.WAITING && ref1T.isAlive() && ++ref1WaitSpins < 5_000_000L) {
            Thread.yield();
        }
        check(ref1T.getState() == Thread.State.WAITING, "15c7 ref1 waiting on ref2 activeHandleChecks");
        bRefEof.onHandle = null;
        // Simulate asynchronous channel EOF while ref1 is parked waiting to commit (ref2 already passed isAlive()).
        bRefEof.alive = false;
        ref2Release.countDown();
        ref2T.join(3000);
        ref1T.join(3000);
        check(ref2Ok[0] && !ref1Ok[0] && ref1Err[0] instanceof IllegalStateException,
                "15c7 positive ref(+1,0) rejected EOF-closed channel after post-wait re-probe");
        check(GmsProviderRuntime.remove(hRefEof.connection, true), "15c7 release ref2");
        check(GmsProviderRuntime.remove(hRefEof.connection, true), "15c7 release hRefEof");

        // 15c7b. R7 (Codex R5 #1): No-wait positive ref(+1,0) MUST run BMS recheck OUTSIDE synchronized Lease.handle()
        // and then probe isAlive(), so an EOF occurring DURING requireEnabledCurrent() MUST be rejected, closed, and evicted.
        GmsProviderDirectory.map.put("auth.refeofnw", makeResolved("auth.refeofnw", "com.google.android.gsf", 20010053, 9421L));
        ContentProviderHolder hRefEofNw = GmsProviderRuntime.acquire("auth.refeofnw", true);
        var bRefEofNw = tx.bindings.get(tx.bindings.size() - 1);
        final Object refEofNwLease;
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hRefEofNw.connection);
            var fLease = cObj.getClass().getDeclaredField("lease");
            fLease.setAccessible(true);
            refEofNwLease = fLease.get(cObj);
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15c7b reflection failed", roe);
        }
        final boolean[] heldLeaseMonitorDuringRecheck = {true};
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            heldLeaseMonitorDuringRecheck[0] = Thread.holdsLock(refEofNwLease);
            bRefEofNw.alive = false;
        };
        boolean eofNwRejected = false;
        try {
            GmsProviderRuntime.ref(hRefEofNw.connection, 1, 0);
        } catch (IllegalStateException expected) {
            eofNwRejected = true;
        } finally {
            GmsProviderDirectory.onRequireEnabled = null;
        }
        boolean evictedFromByAuthorityImmediately = false;
        try {
            var byAuthField = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            byAuthField.setAccessible(true);
            var connField2 = GmsProviderRuntime.class.getDeclaredField("connections");
            connField2.setAccessible(true);
            @SuppressWarnings("unchecked")
            var byAuthMap = (java.util.Map<String, Object>) byAuthField.get(null);
            Object connLock = connField2.get(null);
            synchronized (connLock) {
                evictedFromByAuthorityImmediately = (byAuthMap.get("auth.refeofnw") == null);
            }
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15c7b byAuthority reflection failed", roe);
        }
        int opensBeforeEofNwReopen = tx.opens;
        ContentProviderHolder hRefEofNwFresh = GmsProviderRuntime.acquire("auth.refeofnw", true);
        check(!heldLeaseMonitorDuringRecheck[0],
                "15c7b no-wait BMS recheck ran OUTSIDE Lease.handle() monitor");
        check(eofNwRejected && !bRefEofNw.alive && bRefEofNw.closes == 1
                        && evictedFromByAuthorityImmediately
                        && hRefEofNwFresh != null && hRefEofNwFresh.connection != hRefEofNw.connection
                        && tx.opens == opensBeforeEofNwReopen + 1,
                "15c7b no-wait mid-recheck EOF rejected, closed, and evicted from byAuthority (R7)");
        check(GmsProviderRuntime.remove(hRefEofNw.connection, true) && bRefEofNw.closes == 1, "15c7b release hRefEofNw");
        check(GmsProviderRuntime.remove(hRefEofNwFresh.connection, true), "15c7b release hRefEofNwFresh");

        // 15c7c. Codex R6 A2 (R7): EOF occurring during recheck callback FOLLOWED BY transient BMS IllegalStateException
        // MUST still close and immediately evict the dead connection from byAuthority before rethrowing the BMS error
        // (R8 preservation applies ONLY while binding is healthy).
        GmsProviderDirectory.map.put("auth.refeofbms", makeResolved("auth.refeofbms", "com.google.android.gsf", 20010053, 9422L));
        ContentProviderHolder hRefEofBms = GmsProviderRuntime.acquire("auth.refeofbms", true);
        var bRefEofBms = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.onRequireEnabled = () -> {
            GmsProviderDirectory.onRequireEnabled = null;
            bRefEofBms.alive = false;
            throw new IllegalStateException("15c7c transient BMS error after EOF");
        };
        Throwable eofBmsErr = null;
        try {
            GmsProviderRuntime.ref(hRefEofBms.connection, 1, 0);
        } catch (Throwable t) {
            eofBmsErr = t;
        } finally {
            GmsProviderDirectory.onRequireEnabled = null;
        }
        boolean eofBmsEvictedImmediately = false;
        try {
            var byAuthField = GmsProviderRuntime.class.getDeclaredField("byAuthority");
            byAuthField.setAccessible(true);
            var connField2 = GmsProviderRuntime.class.getDeclaredField("connections");
            connField2.setAccessible(true);
            @SuppressWarnings("unchecked")
            var byAuthMap = (java.util.Map<String, Object>) byAuthField.get(null);
            Object connLock = connField2.get(null);
            synchronized (connLock) {
                eofBmsEvictedImmediately = (byAuthMap.get("auth.refeofbms") == null);
            }
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15c7c byAuthority reflection failed", roe);
        }
        check(eofBmsErr instanceof IllegalStateException
                        && "15c7c transient BMS error after EOF".equals(eofBmsErr.getMessage())
                        && !bRefEofBms.alive && bRefEofBms.closes == 1 && eofBmsEvictedImmediately,
                "15c7c no-wait EOF + transient BMS ISE closed and immediately evicted from byAuthority (A2)");
        int opensBeforeEofBmsReopen = tx.opens;
        ContentProviderHolder hRefEofBmsFresh = GmsProviderRuntime.acquire("auth.refeofbms", true);
        check(hRefEofBmsFresh != null && hRefEofBmsFresh.connection != hRefEofBms.connection
                        && tx.opens == opensBeforeEofBmsReopen + 1,
                "15c7c reopened fresh binding cleanly after EOF + transient BMS eviction");
        check(GmsProviderRuntime.remove(hRefEofBms.connection, true) && bRefEofBms.closes == 1, "15c7c release hRefEofBms");
        check(GmsProviderRuntime.remove(hRefEofBmsFresh.connection, true), "15c7c release hRefEofBmsFresh");

        // 15d24. Codex A6: retryStuckCloseIfOn MUST remove retiring && leaseClosed && !closeUncertain cleanly
        // without issuing a duplicate close().
        GmsProviderDirectory.map.put("auth.retclean", makeResolved("auth.retclean", "com.google.android.gsf", 20010053, 943L));
        ContentProviderHolder hRetClean = GmsProviderRuntime.acquire("auth.retclean", true);
        var bRetClean = tx.bindings.get(tx.bindings.size() - 1);
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hRetClean.connection);
            var fRetiring = cObj.getClass().getDeclaredField("retiring");
            var fLeaseClosed = cObj.getClass().getDeclaredField("leaseClosed");
            fRetiring.setAccessible(true);
            fLeaseClosed.setAccessible(true);
            synchronized (connMap) {
                fRetiring.setBoolean(cObj, true);
                fLeaseClosed.setBoolean(cObj, true);
            }
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d24 reflection setup failed", roe);
        }
        ContentProviderHolder hRetCleanNew = GmsProviderRuntime.acquire("auth.retclean", true);
        check(hRetCleanNew != null && hRetCleanNew.connection != hRetClean.connection && bRetClean.closes == 0,
                "15d24 retryStuckCloseIfOn removed retiring+leaseClosed cleanly with zero duplicate close()");
        check(GmsProviderRuntime.remove(hRetCleanNew.connection, true), "15d24 release hRetCleanNew");

        // 15f6. Codex A2: Primary OOM inside cold-start lease.handle() (after client.acquire() returned Lease)
        // when binding.close() succeeds cleanly MUST NOT park a permanent irrecoverable sentinel.
        GmsProviderDirectory.map.put("auth.coldhoom", makeResolved("auth.coldhoom", "com.google.android.gsf", 20010053, 944L));
        final FakeBinding[] coldHOomBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            coldHOomBinding[0] = b;
            final int[] calls = {0};
            GmsProviderDirectory.onRequireEnabled = () -> {
                // Call 1 after open() is D2ProviderClient.acquire()'s post-open catalogue.isCurrent();
                // Call 2 is cold-start lease.handle()'s catalogue.isCurrent() after Lease is returned.
                if (++calls[0] == 2) {
                    GmsProviderDirectory.onRequireEnabled = null;
                    throw new OutOfMemoryError("cold lease.handle() primary OOM with clean close");
                }
            };
        };
        boolean coldHOomThrown = false;
        try {
            GmsProviderRuntime.acquire("auth.coldhoom", true);
        } catch (OutOfMemoryError expected) {
            coldHOomThrown = true;
        } finally {
            GmsProviderDirectory.onRequireEnabled = null;
        }
        check(coldHOomThrown && coldHOomBinding[0] != null && coldHOomBinding[0].closes == 1
                        && GmsProviderRuntime.drainPendingCloses() == 0,
                "15f6 cold-start lease.handle() primary OOM with clean close did NOT park pending close");
        ContentProviderHolder hAfterColdHOom = null;
        try {
            hAfterColdHOom = GmsProviderRuntime.acquire("auth.coldhoom", true);
        } catch (IllegalStateException blocked) {
            hAfterColdHOom = null;
        }
        check(hAfterColdHOom != null && hAfterColdHOom.connection != null,
                "15f6 cold-start lease.handle() primary OOM with clean close allowed immediate reopen");
        check(GmsProviderRuntime.remove(hAfterColdHOom.connection, true), "15f6 release hAfterColdHOom");

        // 15c8. Codex A4 + GLM #1: positive ref(+1,0) post-wait runs recheckCurrent OUTSIDE c.lease.handle()
        // so transient BMS ISE rejects ref without fail-open AND without closing/evicting the healthy lease.
        GmsProviderDirectory.map.put("auth.refbms", makeResolved("auth.refbms", "com.google.android.gsf", 20010053, 945L));
        ContentProviderHolder hRefBms = GmsProviderRuntime.acquire("auth.refbms", true);
        var bRefBms = tx.bindings.get(tx.bindings.size() - 1);
        final var rb1Entered = new java.util.concurrent.CountDownLatch(1);
        final var rb1Release = new java.util.concurrent.CountDownLatch(1);
        final var rb2Entered = new java.util.concurrent.CountDownLatch(1);
        final var rb2Release = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger rbSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefBms.onHandle = () -> {
            int n = rbSeq.incrementAndGet();
            if (n == 1) {
                rb1Entered.countDown();
                try { rb1Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                rb2Entered.countDown();
                try { rb2Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] rb1Err = new Throwable[1];
        final boolean[] rb1Ok = {false};
        Thread rb1T = new Thread(() -> {
            try { rb1Ok[0] = GmsProviderRuntime.ref(hRefBms.connection, 1, 0); }
            catch (Throwable t) { rb1Err[0] = t; }
        });
        rb1T.setDaemon(true);
        rb1T.start();
        check(rb1Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8 rb1 entered handle");
        final boolean[] rb2Ok = {false};
        Thread rb2T = new Thread(() -> rb2Ok[0] = GmsProviderRuntime.ref(hRefBms.connection, 1, 0));
        rb2T.setDaemon(true);
        rb2T.start();
        long rb2Spins = 0;
        while (rb2T.getState() != Thread.State.BLOCKED && rb2T.isAlive() && ++rb2Spins < 5_000_000L) {
            Thread.yield();
        }
        check(rb2T.getState() == Thread.State.BLOCKED, "15c8 rb2 blocked on lease monitor");
        rb1Release.countDown();
        check(rb2Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8 rb2 entered handle");
        long rb1Spins = 0;
        while (rb1T.getState() != Thread.State.WAITING && rb1T.isAlive() && ++rb1Spins < 5_000_000L) {
            Thread.yield();
        }
        check(rb1T.getState() == Thread.State.WAITING, "15c8 rb1 waiting on rb2 activeHandleChecks");
        bRefBms.onHandle = null;
        GmsProviderDirectory.onRequireEnabled = () -> {
            throw new IllegalStateException("transient BMS error during ref post-wait");
        };
        rb2Release.countDown();
        rb2T.join(3000);
        rb1T.join(3000);
        GmsProviderDirectory.onRequireEnabled = null;
        int opensBeforeRbReuse = tx.opens;
        ContentProviderHolder hRefBmsReused = GmsProviderRuntime.acquire("auth.refbms", true);
        check(rb2Ok[0] && !rb1Ok[0] && rb1Err[0] instanceof IllegalStateException
                        && bRefBms.closes == 0 && bRefBms.alive
                        && hRefBmsReused != null && hRefBmsReused.connection == hRefBms.connection
                        && tx.opens == opensBeforeRbReuse,
                "15c8 positive ref(+1,0) rejected transient BMS ISE via recheckCurrent without closing healthy lease");
        check(GmsProviderRuntime.remove(hRefBmsReused.connection, true), "15c8 release hRefBmsReused");
        check(GmsProviderRuntime.remove(hRefBms.connection, true), "15c8 release rb2");
        check(GmsProviderRuntime.remove(hRefBms.connection, true), "15c8 release hRefBms");

        // 15c8b. Codex A4: post-wait c.lease.handle() itself runs with REUSING_HANDLE=TRUE (zero extra BMS IPC
        // inside Lease.handle() after recheckCurrent succeeds).
        GmsProviderDirectory.map.put("auth.refbms2", makeResolved("auth.refbms2", "com.google.android.gsf", 20010053, 947L));
        ContentProviderHolder hRefBms2 = GmsProviderRuntime.acquire("auth.refbms2", true);
        var bRefBms2 = tx.bindings.get(tx.bindings.size() - 1);
        final var rb2aEntered = new java.util.concurrent.CountDownLatch(1);
        final var rb2aRelease = new java.util.concurrent.CountDownLatch(1);
        final var rb2bEntered = new java.util.concurrent.CountDownLatch(1);
        final var rb2bRelease = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger rb2Seq = new java.util.concurrent.atomic.AtomicInteger();
        bRefBms2.onHandle = () -> {
            int n = rb2Seq.incrementAndGet();
            if (n == 1) {
                rb2aEntered.countDown();
                try { rb2aRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                rb2bEntered.countDown();
                try { rb2bRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] rb2aErr = new Throwable[1];
        final boolean[] rb2aOk = {false};
        Thread rb2aT = new Thread(() -> {
            try { rb2aOk[0] = GmsProviderRuntime.ref(hRefBms2.connection, 1, 0); }
            catch (Throwable t) { rb2aErr[0] = t; }
        });
        rb2aT.setDaemon(true);
        rb2aT.start();
        check(rb2aEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8b rb2a entered handle");
        final boolean[] rb2bOk = {false};
        Thread rb2bT = new Thread(() -> rb2bOk[0] = GmsProviderRuntime.ref(hRefBms2.connection, 1, 0));
        rb2bT.setDaemon(true);
        rb2bT.start();
        long rb2bSpins = 0;
        while (rb2bT.getState() != Thread.State.BLOCKED && rb2bT.isAlive() && ++rb2bSpins < 5_000_000L) {
            Thread.yield();
        }
        check(rb2bT.getState() == Thread.State.BLOCKED, "15c8b rb2b blocked on lease monitor");
        rb2aRelease.countDown();
        check(rb2bEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8b rb2b entered handle");
        long rb2aSpins = 0;
        while (rb2aT.getState() != Thread.State.WAITING && rb2aT.isAlive() && ++rb2aSpins < 5_000_000L) {
            Thread.yield();
        }
        check(rb2aT.getState() == Thread.State.WAITING, "15c8b rb2a waiting on rb2b activeHandleChecks");
        bRefBms2.onHandle = null;
        final int[] reqEnCalls = {0};
        GmsProviderDirectory.onRequireEnabled = () -> {
            if (++reqEnCalls[0] >= 2) {
                throw new IllegalStateException("unexpected extra BMS IPC inside post-wait Lease.handle()");
            }
        };
        rb2bRelease.countDown();
        rb2bT.join(3000);
        rb2aT.join(3000);
        GmsProviderDirectory.onRequireEnabled = null;
        check(rb2bOk[0] && rb2aOk[0] && rb2aErr[0] == null && bRefBms2.closes == 0 && bRefBms2.alive,
                "15c8b positive ref(+1,0) post-wait c.lease.handle() skipped extra BMS IPC");
        check(GmsProviderRuntime.remove(hRefBms2.connection, true), "15c8b release rb2b");
        check(GmsProviderRuntime.remove(hRefBms2.connection, true), "15c8b release rb2a");
        check(GmsProviderRuntime.remove(hRefBms2.connection, true), "15c8b release hRefBms2");

        // 15c8c. R8: No-wait transient BMS IllegalStateException & OutOfMemoryError AND post-wait OutOfMemoryError
        // MUST reject ref(+1,0) directly WITHOUT closing/evicting the healthy binding.
        GmsProviderDirectory.map.put("auth.refbmsnw", makeResolved("auth.refbmsnw", "com.google.android.gsf", 20010053, 9471L));
        ContentProviderHolder hRefNw = GmsProviderRuntime.acquire("auth.refbmsnw", true);
        var bRefNw = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.onRequireEnabled = () -> { throw new IllegalStateException("R8 no-wait transient BMS ISE"); };
        Throwable nwIse = null;
        try { GmsProviderRuntime.ref(hRefNw.connection, 1, 0); } catch (Throwable t) { nwIse = t; }
        GmsProviderDirectory.onRequireEnabled = null;
        check(nwIse instanceof IllegalStateException && bRefNw.alive && bRefNw.closes == 0,
                "15c8c no-wait transient BMS error rejected ref without closing healthy lease");
        GmsProviderDirectory.onRequireEnabled = () -> { throw new OutOfMemoryError("R8 no-wait transient BMS OOM"); };
        Throwable nwOom = null;
        try { GmsProviderRuntime.ref(hRefNw.connection, 1, 0); } catch (Throwable t) { nwOom = t; }
        GmsProviderDirectory.onRequireEnabled = null;
        check(nwOom instanceof OutOfMemoryError && bRefNw.alive && bRefNw.closes == 0,
                "15c8c no-wait transient BMS OOM propagated without closing healthy lease");
        // Post-wait transient BMS OOM variant:
        final var ro1OomEnt = new java.util.concurrent.CountDownLatch(1);
        final var ro1OomRel = new java.util.concurrent.CountDownLatch(1);
        final var ro2OomEnt = new java.util.concurrent.CountDownLatch(1);
        final var ro2OomRel = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger oomSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefNw.onHandle = () -> {
            int n = oomSeq.incrementAndGet();
            if (n == 1) {
                ro1OomEnt.countDown();
                try { ro1OomRel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                ro2OomEnt.countDown();
                try { ro2OomRel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] pwOom1Err = new Throwable[1];
        Thread pwOom1T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRefNw.connection, 1, 0); }
            catch (Throwable t) { pwOom1Err[0] = t; }
        });
        pwOom1T.setDaemon(true);
        pwOom1T.start();
        check(ro1OomEnt.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8c pwOom1 entered handle");
        final boolean[] pwOom2Ok = {false};
        Thread pwOom2T = new Thread(() -> pwOom2Ok[0] = GmsProviderRuntime.ref(hRefNw.connection, 1, 0));
        pwOom2T.setDaemon(true);
        pwOom2T.start();
        long oom2Spins = 0;
        while (pwOom2T.getState() != Thread.State.BLOCKED && pwOom2T.isAlive() && ++oom2Spins < 5_000_000L) { Thread.yield(); }
        ro1OomRel.countDown();
        check(ro2OomEnt.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8c pwOom2 entered handle");
        long oom1Spins = 0;
        while (pwOom1T.getState() != Thread.State.WAITING && pwOom1T.isAlive() && ++oom1Spins < 5_000_000L) { Thread.yield(); }
        bRefNw.onHandle = null;
        GmsProviderDirectory.onRequireEnabled = () -> { throw new OutOfMemoryError("R8 post-wait BMS OOM"); };
        ro2OomRel.countDown();
        pwOom2T.join(3000);
        pwOom1T.join(3000);
        GmsProviderDirectory.onRequireEnabled = null;
        check(pwOom2Ok[0] && pwOom1Err[0] instanceof OutOfMemoryError && bRefNw.alive && bRefNw.closes == 0,
                "15c8c post-wait transient BMS OOM propagated without closing healthy lease");
        check(GmsProviderRuntime.remove(hRefNw.connection, true), "15c8c release pwOom2");
        // R8 (Codex R5 #2): Transient isAlive() probe OutOfMemoryError on multi-holder shared binding (BOTH no-wait
        // and post-wait) MUST propagate Error while keeping binding alive=true, closes=0, and reusable in byAuthority.
        ContentProviderHolder hRefNw2 = GmsProviderRuntime.acquire("auth.refbmsnw", true);
        check(hRefNw2.connection == hRefNw.connection, "15c8c shared binding total==2 for isAlive probe test");
        bRefNw.onIsAlive = () -> {
            bRefNw.onIsAlive = null;
            throw new OutOfMemoryError("R8 no-wait isAlive probe OOM");
        };
        Throwable probeNwOom = null;
        try { GmsProviderRuntime.ref(hRefNw.connection, 1, 0); } catch (Throwable t) { probeNwOom = t; }
        bRefNw.onIsAlive = null;
        int opensBeforeProbeReuse = tx.opens;
        ContentProviderHolder hRefNwReuse = GmsProviderRuntime.acquire("auth.refbmsnw", true);
        check(probeNwOom instanceof OutOfMemoryError && bRefNw.alive && bRefNw.closes == 0
                        && hRefNwReuse != null && hRefNwReuse.connection == hRefNw.connection
                        && tx.opens == opensBeforeProbeReuse,
                "15c8c no-wait isAlive() probe OOM propagated without closing shared binding");
        check(GmsProviderRuntime.remove(hRefNwReuse.connection, true), "15c8c release hRefNwReuse");
        // Post-wait isAlive() probe OutOfMemoryError variant:
        final var pProbe1Ent = new java.util.concurrent.CountDownLatch(1);
        final var pProbe1Rel = new java.util.concurrent.CountDownLatch(1);
        final var pProbe2Ent = new java.util.concurrent.CountDownLatch(1);
        final var pProbe2Rel = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger pProbeSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefNw.onHandle = () -> {
            int n = pProbeSeq.incrementAndGet();
            if (n == 1) {
                pProbe1Ent.countDown();
                try { pProbe1Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                pProbe2Ent.countDown();
                try { pProbe2Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] pProbe1Err = new Throwable[1];
        Thread pProbe1T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRefNw.connection, 1, 0); }
            catch (Throwable t) { pProbe1Err[0] = t; }
        });
        pProbe1T.setDaemon(true);
        pProbe1T.start();
        check(pProbe1Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8c pProbe1 entered handle");
        final boolean[] pProbe2Ok = {false};
        Thread pProbe2T = new Thread(() -> pProbe2Ok[0] = GmsProviderRuntime.ref(hRefNw.connection, 1, 0));
        pProbe2T.setDaemon(true);
        pProbe2T.start();
        long pProbe2Spins = 0;
        while (pProbe2T.getState() != Thread.State.BLOCKED && pProbe2T.isAlive() && ++pProbe2Spins < 5_000_000L) { Thread.yield(); }
        pProbe1Rel.countDown();
        check(pProbe2Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8c pProbe2 entered handle");
        long pProbe1Spins = 0;
        while (pProbe1T.getState() != Thread.State.WAITING && pProbe1T.isAlive() && ++pProbe1Spins < 5_000_000L) { Thread.yield(); }
        bRefNw.onHandle = null;
        bRefNw.onIsAlive = () -> {
            bRefNw.onIsAlive = null;
            throw new OutOfMemoryError("R8 post-wait isAlive probe OOM");
        };
        pProbe2Rel.countDown();
        pProbe2T.join(3000);
        pProbe1T.join(3000);
        bRefNw.onIsAlive = null;
        check(pProbe2Ok[0] && pProbe1Err[0] instanceof OutOfMemoryError && bRefNw.alive && bRefNw.closes == 0,
                "15c8c post-wait isAlive() probe OOM propagated without closing shared binding");
        check(GmsProviderRuntime.remove(hRefNw.connection, true), "15c8c release pProbe2");
        check(GmsProviderRuntime.remove(hRefNw2.connection, true), "15c8c release hRefNw2");
        check(GmsProviderRuntime.remove(hRefNw.connection, true) && !bRefNw.alive && bRefNw.closes == 1, "15c8c release hRefNw");

        // 15c8d. R3/R6: Post-wait SecurityException revocation (disabled owner / session revoked) while ON
        // MUST close and evict the revoked binding (matching main).
        GmsProviderDirectory.map.put("auth.refrev", makeResolved("auth.refrev", "com.google.android.gsf", 20010053, 9472L));
        ContentProviderHolder hRefRev = GmsProviderRuntime.acquire("auth.refrev", true);
        var bRefRev = tx.bindings.get(tx.bindings.size() - 1);
        final var rv1Ent = new java.util.concurrent.CountDownLatch(1);
        final var rv1Rel = new java.util.concurrent.CountDownLatch(1);
        final var rv2Ent = new java.util.concurrent.CountDownLatch(1);
        final var rv2Rel = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger rvSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefRev.onHandle = () -> {
            int n = rvSeq.incrementAndGet();
            if (n == 1) {
                rv1Ent.countDown();
                try { rv1Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                rv2Ent.countDown();
                try { rv2Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] rv1Err = new Throwable[1];
        Thread rv1T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRefRev.connection, 1, 0); }
            catch (Throwable t) { rv1Err[0] = t; }
        });
        rv1T.setDaemon(true);
        rv1T.start();
        check(rv1Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8d rv1 entered handle");
        final boolean[] rv2Ok = {false};
        Thread rv2T = new Thread(() -> rv2Ok[0] = GmsProviderRuntime.ref(hRefRev.connection, 1, 0));
        rv2T.setDaemon(true);
        rv2T.start();
        long rv2Spins = 0;
        while (rv2T.getState() != Thread.State.BLOCKED && rv2T.isAlive() && ++rv2Spins < 5_000_000L) { Thread.yield(); }
        rv1Rel.countDown();
        check(rv2Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8d rv2 entered handle");
        long rv1Spins = 0;
        while (rv1T.getState() != Thread.State.WAITING && rv1T.isAlive() && ++rv1Spins < 5_000_000L) { Thread.yield(); }
        bRefRev.onHandle = null;
        GmsProviderDirectory.map.get("auth.refrev").enabled = false;
        rv2Rel.countDown();
        rv2T.join(3000);
        rv1T.join(3000);
        GmsProviderDirectory.map.get("auth.refrev").enabled = true;
        check(rv2Ok[0] && rv1Err[0] instanceof SecurityException && !bRefRev.alive && bRefRev.closes == 1,
                "15c8d post-wait SecurityException revocation closed and evicted revoked binding");
        check(GmsProviderRuntime.remove(hRefRev.connection, true), "15c8d release rv2");
        check(GmsProviderRuntime.remove(hRefRev.connection, true) && bRefRev.closes == 1, "15c8d release hRefRev");

        // 15c8d-nw-r3 & 15c8d-nw-r6: No-wait R3 (session revoked) & R6 (owner disabled) while ON reject & close binding.
        GmsProviderDirectory.map.put("auth.refrevnw", makeResolved("auth.refrevnw", "com.google.android.gsf", 20010053, 9473L));
        ContentProviderHolder hRevNw3 = GmsProviderRuntime.acquire("auth.refrevnw", true);
        var bRevNw3 = tx.bindings.get(tx.bindings.size() - 1);
        GmsM403Runtime.sessionCurrent = false;
        denied(() -> GmsProviderRuntime.ref(hRevNw3.connection, 1, 0),
                "15c8d-nw-r3 no-wait session revocation rejected and closed binding");
        GmsM403Runtime.sessionCurrent = true;
        check(!bRevNw3.alive && bRevNw3.closes == 1,
                "15c8d-nw-r3 no-wait session revocation closed binding");
        check(GmsProviderRuntime.remove(hRevNw3.connection, true) && bRevNw3.closes == 1, "15c8d-nw-r3 release");

        ContentProviderHolder hRevNw6 = GmsProviderRuntime.acquire("auth.refrevnw", true);
        var bRevNw6 = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.map.get("auth.refrevnw").enabled = false;
        denied(() -> GmsProviderRuntime.ref(hRevNw6.connection, 1, 0),
                "15c8d-nw-r6 no-wait disabled owner rejected and closed binding");
        GmsProviderDirectory.map.get("auth.refrevnw").enabled = true;
        check(!bRevNw6.alive && bRevNw6.closes == 1,
                "15c8d-nw-r6 no-wait disabled owner closed binding");
        check(GmsProviderRuntime.remove(hRevNw6.connection, true) && bRevNw6.closes == 1, "15c8d-nw-r6 release");

        // 15c8d-pw-r3: Post-wait R3 (session/installation revoked during wait while ON) closes & evicts revoked binding.
        ContentProviderHolder hRevPw3 = GmsProviderRuntime.acquire("auth.refrevnw", true);
        var bRevPw3 = tx.bindings.get(tx.bindings.size() - 1);
        final var r3p1Ent = new java.util.concurrent.CountDownLatch(1);
        final var r3p1Rel = new java.util.concurrent.CountDownLatch(1);
        final var r3p2Ent = new java.util.concurrent.CountDownLatch(1);
        final var r3p2Rel = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger r3pSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRevPw3.onHandle = () -> {
            int n = r3pSeq.incrementAndGet();
            if (n == 1) {
                r3p1Ent.countDown();
                try { r3p1Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                r3p2Ent.countDown();
                try { r3p2Rel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] r3p1Err = new Throwable[1];
        Thread r3p1T = new Thread(() -> {
            try { GmsProviderRuntime.ref(hRevPw3.connection, 1, 0); }
            catch (Throwable t) { r3p1Err[0] = t; }
        });
        r3p1T.setDaemon(true);
        r3p1T.start();
        check(r3p1Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8d-pw-r3 p1 entered handle");
        final boolean[] r3p2Ok = {false};
        Thread r3p2T = new Thread(() -> r3p2Ok[0] = GmsProviderRuntime.ref(hRevPw3.connection, 1, 0));
        r3p2T.setDaemon(true);
        r3p2T.start();
        long r3p2Spins = 0;
        while (r3p2T.getState() != Thread.State.BLOCKED && r3p2T.isAlive() && ++r3p2Spins < 5_000_000L) { Thread.yield(); }
        r3p1Rel.countDown();
        check(r3p2Ent.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c8d-pw-r3 p2 entered handle");
        long r3p1Spins = 0;
        while (r3p1T.getState() != Thread.State.WAITING && r3p1T.isAlive() && ++r3p1Spins < 5_000_000L) { Thread.yield(); }
        bRevPw3.onHandle = null;
        GmsM403Runtime.sessionCurrent = false;
        r3p2Rel.countDown();
        r3p2T.join(3000);
        r3p1T.join(3000);
        GmsM403Runtime.sessionCurrent = true;
        check(r3p2Ok[0] && r3p1Err[0] instanceof SecurityException && !bRevPw3.alive && bRevPw3.closes == 1,
                "15c8d-pw-r3 post-wait session revocation closed and evicted revoked binding");
        check(GmsProviderRuntime.remove(hRevPw3.connection, true), "15c8d-pw-r3 release p2");
        check(GmsProviderRuntime.remove(hRevPw3.connection, true) && bRevPw3.closes == 1, "15c8d-pw-r3 release hRevPw3");

        // 15c9. Decision 1a (R9): Multi-holder OFF during positive ref(+1,0) post-wait MUST throw SecurityException without closing shared lease.
        GmsProviderDirectory.map.put("auth.refoff", makeResolved("auth.refoff", "com.google.android.gsf", 20010053, 948L));
        ContentProviderHolder hRefOff = GmsProviderRuntime.acquire("auth.refoff", true);
        ContentProviderHolder hRefOff2 = GmsProviderRuntime.acquire("auth.refoff", true);
        var bRefOff = tx.bindings.get(tx.bindings.size() - 1);
        final var ro1Entered = new java.util.concurrent.CountDownLatch(1);
        final var ro1Release = new java.util.concurrent.CountDownLatch(1);
        final var ro2Entered = new java.util.concurrent.CountDownLatch(1);
        final var ro2Release = new java.util.concurrent.CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger roSeq = new java.util.concurrent.atomic.AtomicInteger();
        bRefOff.onHandle = () -> {
            int n = roSeq.incrementAndGet();
            if (n == 1) {
                ro1Entered.countDown();
                try { ro1Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            } else if (n == 2) {
                ro2Entered.countDown();
                try { ro2Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final Throwable[] ro1Err = new Throwable[1];
        final boolean[] ro1Ok = {false};
        Thread ro1T = new Thread(() -> {
            try { ro1Ok[0] = GmsProviderRuntime.ref(hRefOff.connection, 1, 0); }
            catch (Throwable t) { ro1Err[0] = t; }
        });
        ro1T.setDaemon(true);
        ro1T.start();
        check(ro1Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c9 ro1 entered handle");
        final Throwable[] ro2Err = new Throwable[1];
        final boolean[] ro2Ok = {false};
        Thread ro2T = new Thread(() -> {
            try { ro2Ok[0] = GmsProviderRuntime.ref(hRefOff.connection, 1, 0); }
            catch (Throwable t) { ro2Err[0] = t; }
        });
        ro2T.setDaemon(true);
        ro2T.start();
        long ro2Spins = 0;
        while (ro2T.getState() != Thread.State.BLOCKED && ro2T.isAlive() && ++ro2Spins < 5_000_000L) {
            Thread.yield();
        }
        check(ro2T.getState() == Thread.State.BLOCKED, "15c9 ro2 blocked on lease monitor");
        ro1Release.countDown();
        check(ro2Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15c9 ro2 entered handle");
        long ro1Spins = 0;
        while (ro1T.getState() != Thread.State.WAITING && ro1T.isAlive() && ++ro1Spins < 5_000_000L) {
            Thread.yield();
        }
        check(ro1T.getState() == Thread.State.WAITING, "15c9 ro1 waiting on ro2 activeHandleChecks");
        bRefOff.onHandle = null;
        GmsM403Flags.contentEnabled = false;
        ro2Release.countDown();
        ro2T.join(3000);
        ro1T.join(3000);
        GmsM403Flags.contentEnabled = true;
        check(!ro2Ok[0] && ro2Err[0] instanceof SecurityException
                        && !ro1Ok[0] && ro1Err[0] instanceof SecurityException
                        && bRefOff.closes == 0 && bRefOff.alive,
                "15c9 positive ref(+1,0) rejected OFF during wait without closing healthy lease");
        check(GmsProviderRuntime.remove(hRefOff2.connection, true), "15c9 release hRefOff2");
        check(GmsProviderRuntime.remove(hRefOff.connection, true) && !bRefOff.alive && bRefOff.closes == 1, "15c9 release hRefOff");

        // 15d26. GLM #3: acquire() arriving while a healthy remove()/close() is in-flight MUST wait via
        // hasInFlightClose() and open a fresh lease cleanly (zero false Retiring provider close pending ISE).
        GmsProviderDirectory.map.put("auth.inclose", makeResolved("auth.inclose", "com.google.android.gsf", 20010053, 949L));
        ContentProviderHolder hInClose = GmsProviderRuntime.acquire("auth.inclose", true);
        var bInClose = tx.bindings.get(tx.bindings.size() - 1);
        final var icCloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var icCloseRelease = new java.util.concurrent.CountDownLatch(1);
        bInClose.onClose = () -> {
            bInClose.onClose = null;
            icCloseEntered.countDown();
            try { icCloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final boolean[] icRemOk = {false};
        Thread icRemT = new Thread(() -> icRemOk[0] = GmsProviderRuntime.remove(hInClose.connection, true));
        icRemT.setDaemon(true);
        icRemT.start();
        check(icCloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d26 remove entered close()");
        final ContentProviderHolder[] icAcqHolder = new ContentProviderHolder[1];
        final Throwable[] icAcqErr = new Throwable[1];
        Thread icAcqT = new Thread(() -> {
            try { icAcqHolder[0] = GmsProviderRuntime.acquire("auth.inclose", true); }
            catch (Throwable t) { icAcqErr[0] = t; }
        });
        icAcqT.setDaemon(true);
        icAcqT.start();
        long icSpins = 0;
        while (icAcqT.getState() != Thread.State.WAITING && icAcqT.isAlive() && ++icSpins < 5_000_000L) {
            Thread.yield();
        }
        boolean icWaited = icAcqT.getState() == Thread.State.WAITING;
        icCloseRelease.countDown();
        icRemT.join(3000);
        icAcqT.join(3000);
        check(icWaited && icRemOk[0] && icAcqErr[0] == null && icAcqHolder[0] != null
                        && icAcqHolder[0].connection != hInClose.connection && bInClose.closes == 1,
                "15d26 acquire() waited for in-flight healthy close() and opened fresh lease cleanly");
        check(GmsProviderRuntime.remove(icAcqHolder[0].connection, true), "15d26 release icAcqHolder");

        // 15d27. GLM #4: retryStuckCloseIfOn MUST NOT steal close from an owner remove()/died() waiting on
        // activeHandleChecks==0 (ownerCloseWaiters>0).
        GmsProviderDirectory.map.put("auth.ownwait", makeResolved("auth.ownwait", "com.google.android.gsf", 20010053, 950L));
        ContentProviderHolder hOwnWait = GmsProviderRuntime.acquire("auth.ownwait", true);
        var bOwnWait = tx.bindings.get(tx.bindings.size() - 1);
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hOwnWait.connection);
            var fRetiring = cObj.getClass().getDeclaredField("retiring");
            var fOwnWaiters = cObj.getClass().getDeclaredField("ownerCloseWaiters");
            fRetiring.setAccessible(true);
            fOwnWaiters.setAccessible(true);
            synchronized (connMap) {
                fRetiring.setBoolean(cObj, true);
                fOwnWaiters.setInt(cObj, 1);
            }
            var mRetry = GmsProviderRuntime.class.getDeclaredMethod("retryStuckCloseIfOn", cObj.getClass());
            mRetry.setAccessible(true);
            mRetry.invoke(null, cObj);
            check(bOwnWait.closes == 0 && connMap.get(hOwnWait.connection) == cObj,
                    "15d27 retryStuckCloseIfOn did NOT steal close from waiting owner remove()");
            synchronized (connMap) {
                fOwnWaiters.setInt(cObj, 0);
                connMap.notifyAll();
            }
            check(GmsProviderRuntime.remove(hOwnWait.connection, true) && bOwnWait.closes == 1,
                    "15d27 owner remove() completed close cleanly after ownerCloseWaiters cleared");
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d27 reflection setup failed", roe);
        }

        // 15d25. Codex A3: reuse commit path MUST wait for parked refCommitWaiters==0 BEFORE running pass-2
        // so parked healthy ref(+1,0) threads cannot wake up mid-pass-2 and exhaust reuse retries.
        GmsProviderDirectory.map.put("auth.refwait", makeResolved("auth.refwait", "com.google.android.gsf", 20010053, 946L));
        ContentProviderHolder hRefWait = GmsProviderRuntime.acquire("auth.refwait", true);
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hRefWait.connection);
            var fRefWaiters = cObj.getClass().getDeclaredField("refCommitWaiters");
            fRefWaiters.setAccessible(true);
            synchronized (connMap) { fRefWaiters.setInt(cObj, 1); }
            final ContentProviderHolder[] rwHolder = new ContentProviderHolder[1];
            final Throwable[] rwErr = new Throwable[1];
            Thread rwThread = new Thread(() -> {
                try { rwHolder[0] = GmsProviderRuntime.acquire("auth.refwait", true); }
                catch (Throwable t) { rwErr[0] = t; }
            });
            rwThread.setDaemon(true);
            rwThread.start();
            long rwSpins = 0;
            while (rwThread.getState() != Thread.State.WAITING && rwThread.isAlive() && ++rwSpins < 5_000_000L) {
                Thread.yield();
            }
            boolean waitedOnRefWaiters = rwThread.getState() == Thread.State.WAITING;
            synchronized (connMap) {
                fRefWaiters.setInt(cObj, 0);
                connMap.notifyAll();
            }
            rwThread.join(3000);
            check(waitedOnRefWaiters && rwErr[0] == null && rwHolder[0] != null && rwHolder[0].connection == hRefWait.connection,
                    "15d25 reuse waited for parked refCommitWaiters before running pass-2");
            check(GmsProviderRuntime.remove(rwHolder[0].connection, true), "15d25 release rwHolder");
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d25 reflection setup failed", roe);
        }
        check(GmsProviderRuntime.remove(hRefWait.connection, true), "15d25 release hRefWait");

        // 15d28. GLM #1: healthy reuse acquire() encountering 19 consecutive concurrent activeHandleChecks waves
        // MUST drain monotonically inside for(commitPass) without hitting reuseRetries>8 false Provider reuse contention.
        GmsProviderDirectory.Resolved res24 = makeResolved("auth.reuse24", "com.google.android.gsf", 20010053, 951L);
        GmsProviderDirectory.map.put("auth.reuse24", res24);
        ContentProviderHolder hReuse24 = GmsProviderRuntime.acquire("auth.reuse24", true);
        int opensBefore24 = tx.opens;
        try {
            var connField = GmsProviderRuntime.class.getDeclaredField("connections");
            connField.setAccessible(true);
            @SuppressWarnings("unchecked")
            var connMap = (java.util.Map<IBinder, Object>) connField.get(null);
            Object cObj = connMap.get(hReuse24.connection);
            var fActiveChecks = cObj.getClass().getDeclaredField("activeHandleChecks");
            fActiveChecks.setAccessible(true);
            final java.util.concurrent.atomic.AtomicInteger wave = new java.util.concurrent.atomic.AtomicInteger();
            final Object helperLock = new Object();
            final boolean[] helperArm = {false};
            final boolean[] helperStop = {false};
            final Thread[] r24TargetRef = new Thread[1];
            Thread helper = new Thread(() -> {
                while (true) {
                    synchronized (helperLock) {
                        while (!helperArm[0] && !helperStop[0]) {
                            try { helperLock.wait(); } catch (InterruptedException ie) { return; }
                        }
                        if (helperStop[0]) return;
                        helperArm[0] = false;
                    }
                    Thread target = r24TargetRef[0];
                    long spins = 0;
                    while (target != null && target.getState() != Thread.State.WAITING && target.isAlive() && ++spins < 5_000_000L) {
                        Thread.yield();
                    }
                    synchronized (connMap) {
                        try { fActiveChecks.setInt(cObj, 0); } catch (IllegalAccessException ignored) {}
                        connMap.notifyAll();
                    }
                }
            });
            helper.setDaemon(true);
            helper.start();
            GmsProviderDirectory.onAfterResolve = () -> {
                if (wave.incrementAndGet() <= 19) {
                    synchronized (connMap) {
                        try { fActiveChecks.setInt(cObj, 1); } catch (IllegalAccessException ignored) {}
                    }
                    synchronized (helperLock) {
                        helperArm[0] = true;
                        helperLock.notifyAll();
                    }
                }
            };
            final ContentProviderHolder[] r24Holder = new ContentProviderHolder[1];
            final Throwable[] r24Err = new Throwable[1];
            Thread r24Target = new Thread(() -> {
                try { r24Holder[0] = GmsProviderRuntime.acquire("auth.reuse24", true, res24); }
                catch (Throwable t) { r24Err[0] = t; }
            });
            r24TargetRef[0] = r24Target;
            r24Target.setDaemon(true);
            r24Target.start();
            r24Target.join(5000);
            GmsProviderDirectory.onAfterResolve = null;
            synchronized (helperLock) {
                helperStop[0] = true;
                helperLock.notifyAll();
            }
            helper.join(2000);
            synchronized (connMap) {
                fActiveChecks.setInt(cObj, 0);
                connMap.notifyAll();
            }
            check(r24Err[0] == null && r24Holder[0] != null && r24Holder[0].connection == hReuse24.connection
                            && wave.get() == 20 && tx.opens == opensBefore24,
                    "15d28 healthy reuse drained 19 consecutive activeHandleChecks waves with zero false ISE");
            check(GmsProviderRuntime.remove(r24Holder[0].connection, true), "15d28 release r24Holder");
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d28 reflection setup failed", roe);
        }
        check(GmsProviderRuntime.remove(hReuse24.connection, true), "15d28 release hReuse24");

        // 15f7. Codex A1: Recoverable RuntimeException close failure inside client.acquire() (before Lease exists)
        // MUST retain TrackedBinding in pendingCloses so T1 retries it and recovers the authority cleanly once close succeeds.
        GmsProviderDirectory.map.put("auth.acqrec", makeResolved("auth.acqrec", "com.google.android.gsf", 20010053, 952L));
        final FakeBinding[] acqRecBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            acqRecBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                b.failClose = true;
                throw new IllegalStateException("client.acquire handle failed with recoverable close ISE");
            };
        };
        boolean acqRecFailed = false;
        try {
            GmsProviderRuntime.acquire("auth.acqrec", true);
        } catch (IllegalStateException expected) {
            acqRecFailed = true;
        }
        int closesAfterAcqRec = acqRecBinding[0] != null ? acqRecBinding[0].closes : 0;
        boolean acqRecBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.acqrec", true);
        } catch (IllegalStateException expected) {
            acqRecBlocked = true;
        }
        check(acqRecFailed && acqRecBlocked && acqRecBinding[0] != null && acqRecBinding[0].closes == closesAfterAcqRec + 1,
                "15f7 recoverable client.acquire() close failure retried once via T1 while still failing");
        acqRecBinding[0].failClose = false;
        ContentProviderHolder hAcqRecRecovered = null;
        try {
            hAcqRecRecovered = GmsProviderRuntime.acquire("auth.acqrec", true);
        } catch (IllegalStateException permanentLock) {
            hAcqRecRecovered = null;
        }
        check(hAcqRecRecovered != null && hAcqRecRecovered.connection != null
                        && acqRecBinding[0].closes == closesAfterAcqRec + 2,
                "15f7 recoverable client.acquire() close failure retried via pendingCloses and recovered authority");
        check(GmsProviderRuntime.remove(hAcqRecRecovered.connection, true), "15f7 release hAcqRecRecovered");

        // 15f8. GLM #1: When client.acquire() primary failure is an Error and raw.close() fails with a recoverable
        // RuntimeException (!fatalClose), the recoverable close RuntimeException MUST be surfaced (not swallowed behind Error).
        GmsProviderDirectory.map.put("auth.acqerrrt", makeResolved("auth.acqerrrt", "com.google.android.gsf", 20010053, 955L));
        final FakeBinding[] acqErrRtBinding = new FakeBinding[1];
        tx.onCreated = b -> {
            tx.onCreated = null;
            acqErrRtBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                b.failClose = true;
                throw new AssertionError("primary acquire Error with recoverable close RuntimeException");
            };
        };
        Throwable acqErrRtCaught = null;
        try {
            GmsProviderRuntime.acquire("auth.acqerrrt", true);
        } catch (Throwable t) {
            acqErrRtCaught = t;
        }
        check(acqErrRtCaught instanceof IllegalStateException
                        && acqErrRtCaught.getSuppressed().length > 0
                        && acqErrRtCaught.getSuppressed()[0] instanceof AssertionError,
                "15f8 client.acquire() Error primary surfaced recoverable close RuntimeException instead of swallowing it");
        acqErrRtBinding[0].failClose = false;
        ContentProviderHolder hAcqErrRtRec = GmsProviderRuntime.acquire("auth.acqerrrt", true);
        check(hAcqErrRtRec != null && hAcqErrRtRec.connection != null, "15f8 recovered after close succeeded");
        check(GmsProviderRuntime.remove(hAcqErrRtRec.connection, true), "15f8 release hAcqErrRtRec");

        // 15d29. Codex A2: Two concurrent acquire() threads racing on a stuck retiring connection whose close succeeds:
        // loser of retryStuckCloseIfOn() MUST return to entry wait via hasInFlightClose() instead of throwing false ISE.
        GmsProviderDirectory.map.put("auth.t1race", makeResolved("auth.t1race", "com.google.android.gsf", 20010053, 953L));
        ContentProviderHolder hT1Race = GmsProviderRuntime.acquire("auth.t1race", true);
        var bT1Race = tx.bindings.get(tx.bindings.size() - 1);
        bT1Race.failClose = true;
        boolean t1InitFailed = false;
        try { GmsProviderRuntime.remove(hT1Race.connection, true); }
        catch (IllegalStateException expected) { t1InitFailed = true; }
        check(t1InitFailed, "15d29 initial remove() left stuck retiring entry");
        bT1Race.failClose = false;
        // Both T_a and T_b read retiring=hT1Race concurrently by syncing on a 2-thread barrier in GmsProviderDirectory.onAfterResolve
        // (via 2-arg acquire with different generation so both run requireAuthorityOwnerCurrent before retryStuckCloseIfOn!).
        GmsProviderDirectory.Resolved t1Gen2 = makeResolved("auth.t1race", "com.google.android.gsf", 20010053, 954L);
        GmsProviderDirectory.map.put("auth.t1race", t1Gen2);
        final var t1Barrier = new java.util.concurrent.CountDownLatch(2);
        final java.util.concurrent.atomic.AtomicInteger t1ResCalls = new java.util.concurrent.atomic.AtomicInteger();
        GmsProviderDirectory.onAfterResolve = () -> {
            if (t1ResCalls.incrementAndGet() <= 2) {
                t1Barrier.countDown();
                try { t1Barrier.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        final var t1CloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var t1CloseRelease = new java.util.concurrent.CountDownLatch(1);
        bT1Race.onClose = () -> {
            bT1Race.onClose = null;
            t1CloseEntered.countDown();
            try { t1CloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final ContentProviderHolder[] t1Holders = new ContentProviderHolder[2];
        final Throwable[] t1Errs = new Throwable[2];
        Thread t1A = new Thread(() -> {
            try { t1Holders[0] = GmsProviderRuntime.acquire("auth.t1race", true, t1Gen2); }
            catch (Throwable t) { t1Errs[0] = t; }
        });
        Thread t1B = new Thread(() -> {
            try { t1Holders[1] = GmsProviderRuntime.acquire("auth.t1race", true, t1Gen2); }
            catch (Throwable t) { t1Errs[1] = t; }
        });
        t1A.setDaemon(true);
        t1B.setDaemon(true);
        t1A.start();
        t1B.start();
        check(t1CloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d29 T1 winner entered close()");
        // Wait until the other thread loops back to entry wait (Thread.State.WAITING on hasInFlightClose) or terminates.
        long t1Spins = 0;
        while (++t1Spins < 5_000_000L) {
            boolean aWait = t1A.getState() == Thread.State.WAITING || !t1A.isAlive();
            boolean bWait = t1B.getState() == Thread.State.WAITING || !t1B.isAlive();
            if (aWait && bWait) break;
            Thread.yield();
        }
        t1CloseRelease.countDown();
        t1A.join(3000);
        t1B.join(3000);
        GmsProviderDirectory.onAfterResolve = null;
        check(t1Errs[0] == null && t1Errs[1] == null && t1Holders[0] != null && t1Holders[1] != null
                        && t1Holders[0].connection == t1Holders[1].connection
                        && t1Holders[0].connection != hT1Race.connection,
                "15d29 concurrent acquire() racing on T1 waited for winner close() instead of throwing false ISE");
        check(GmsProviderRuntime.remove(t1Holders[0].connection, true), "15d29 release t1Holders[0]");
        check(GmsProviderRuntime.remove(t1Holders[1].connection, true), "15d29 release t1Holders[1]");

        // 15f9. Codex A1: client.acquire() primary Error with enableSuppression=false + recoverable close RuntimeException
        // MUST still surface the close RuntimeException via tracked.lastCloseError (not rethrow primary Error).
        GmsProviderDirectory.map.put("auth.nosuppacq", makeResolved("auth.nosuppacq", "com.google.android.gsf", 20010053, 956L));
        final FakeBinding[] noSuppAcqBinding = new FakeBinding[1];
        final IllegalStateException noSuppAcqCloseRt = new IllegalStateException("15f9 recoverable close rt");
        tx.onCreated = b -> {
            tx.onCreated = null;
            noSuppAcqBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                b.failCloseRuntime = noSuppAcqCloseRt;
                throw new Error("15f9 primary no-suppression error", null, false, true) {};
            };
        };
        Throwable noSuppAcqCaught = null;
        try {
            GmsProviderRuntime.acquire("auth.nosuppacq", true);
        } catch (Throwable t) {
            noSuppAcqCaught = t;
        }
        check(noSuppAcqCaught == noSuppAcqCloseRt,
                "15f9 client.acquire() suppression-disabled primary Error still surfaced recoverable close RuntimeException");
        noSuppAcqBinding[0].failCloseRuntime = null;
        ContentProviderHolder hNoSuppAcqRec = GmsProviderRuntime.acquire("auth.nosuppacq", true);
        check(hNoSuppAcqRec != null && hNoSuppAcqRec.connection != null, "15f9 recovered after close succeeded");
        check(GmsProviderRuntime.remove(hNoSuppAcqRec.connection, true), "15f9 release hNoSuppAcqRec");

        // 15f9b. Codex A1 (cold-start lease.handle() path): primary Error with enableSuppression=false + recoverable close
        // RuntimeException MUST still surface the close RuntimeException via tracked.lastCloseError.
        GmsProviderDirectory.map.put("auth.nosupphdl", makeResolved("auth.nosupphdl", "com.google.android.gsf", 20010053, 957L));
        final FakeBinding[] noSuppHdlBinding = new FakeBinding[1];
        final IllegalStateException noSuppHdlCloseRt = new IllegalStateException("15f9b recoverable handle close rt");
        tx.onCreated = b -> {
            tx.onCreated = null;
            noSuppHdlBinding[0] = b;
            final int[] hCalls = {0};
            b.onHandle = () -> {
                if (++hCalls[0] == 2) {
                    b.onHandle = null;
                    b.failCloseRuntime = noSuppHdlCloseRt;
                    throw new Error("15f9b primary handle no-suppression error", null, false, true) {};
                }
            };
        };
        Throwable noSuppHdlCaught = null;
        try {
            GmsProviderRuntime.acquire("auth.nosupphdl", true);
        } catch (Throwable t) {
            noSuppHdlCaught = t;
        }
        check(noSuppHdlCaught == noSuppHdlCloseRt,
                "15f9b cold-start lease.handle() suppression-disabled primary Error still surfaced recoverable close RuntimeException");
        noSuppHdlBinding[0].failCloseRuntime = null;
        ContentProviderHolder hNoSuppHdlRec = GmsProviderRuntime.acquire("auth.nosupphdl", true);
        check(hNoSuppHdlRec != null && hNoSuppHdlRec.connection != null, "15f9b recovered after close succeeded");
        check(GmsProviderRuntime.remove(hNoSuppHdlRec.connection, true), "15f9b release hNoSuppHdlRec");

        // 15f10. Codex A2: Cold-start attaches primary Error to a singleton recoverable close RuntimeException;
        // T1 retry re-throwing that SAME RuntimeException (carrying suppressed Error) MUST NOT mark PendingClose
        // irrecoverable — subsequent T1 once raw.close() recovers MUST close and unblock the authority.
        GmsProviderDirectory.map.put("auth.singlert", makeResolved("auth.singlert", "com.google.android.gsf", 20010053, 958L));
        final FakeBinding[] singleRtBinding = new FakeBinding[1];
        final IllegalStateException singletonCloseRt = new IllegalStateException("15f10 singleton close rt");
        tx.onCreated = b -> {
            tx.onCreated = null;
            singleRtBinding[0] = b;
            b.onHandle = () -> {
                b.onHandle = null;
                b.failCloseRuntime = singletonCloseRt;
                throw new AssertionError("15f10 primary acquire Error");
            };
        };
        Throwable singleRtFirst = null;
        try {
            GmsProviderRuntime.acquire("auth.singlert", true);
        } catch (Throwable t) {
            singleRtFirst = t;
        }
        check(singleRtFirst == singletonCloseRt && singletonCloseRt.getSuppressed().length > 0
                        && singletonCloseRt.getSuppressed()[0] instanceof AssertionError,
                "15f10 first cold-start attached primary Error onto singleton close RuntimeException");
        int closesBeforeSingleRetry = singleRtBinding[0].closes;
        Throwable singleRtSecond = null;
        try {
            GmsProviderRuntime.acquire("auth.singlert", true);
        } catch (Throwable t) {
            singleRtSecond = t;
        }
        check(singleRtSecond instanceof IllegalStateException && singleRtSecond != singletonCloseRt
                        && singleRtBinding[0].closes == closesBeforeSingleRetry + 1,
                "15f10 T1 retry re-throwing singleton RuntimeException did NOT throw as fatal or mark irrecoverable");
        singleRtBinding[0].failCloseRuntime = null;
        ContentProviderHolder hSingleRtRec = null;
        try {
            hSingleRtRec = GmsProviderRuntime.acquire("auth.singlert", true);
        } catch (IllegalStateException falselyIrrecoverable) {
            hSingleRtRec = null;
        }
        check(hSingleRtRec != null && hSingleRtRec.connection != null
                        && singleRtBinding[0].closes == closesBeforeSingleRetry + 2,
                "15f10 singleton close RuntimeException with prior suppressed Error remained retryable and recovered");
        check(GmsProviderRuntime.remove(hSingleRtRec.connection, true), "15f10 release hSingleRtRec");

        // 15f10b. Codex A2 (parked Lease variant via handleFailed): same singleton close RuntimeException carrying
        // suppressed Error MUST also remain retryable when parked as a Lease in pendingCloses.
        GmsProviderDirectory.map.put("auth.singlelease", makeResolved("auth.singlelease", "com.google.android.gsf", 20010053, 959L));
        final FakeBinding[] singleLeaseBinding = new FakeBinding[1];
        final IllegalStateException singletonLeaseCloseRt = new IllegalStateException("15f10b singleton lease close rt");
        tx.onCreated = b -> {
            tx.onCreated = null;
            singleLeaseBinding[0] = b;
            final int[] hCalls = {0};
            b.onHandle = () -> {
                if (++hCalls[0] == 2) {
                    b.onHandle = null;
                    b.failCloseRuntime = singletonLeaseCloseRt;
                    throw new AssertionError("15f10b primary handle Error");
                }
            };
        };
        Throwable singleLeaseFirst = null;
        try {
            GmsProviderRuntime.acquire("auth.singlelease", true);
        } catch (Throwable t) {
            singleLeaseFirst = t;
        }
        check(singleLeaseFirst == singletonLeaseCloseRt && singletonLeaseCloseRt.getSuppressed().length > 0
                        && singletonLeaseCloseRt.getSuppressed()[0] instanceof AssertionError,
                "15f10b cold handleFailed attached primary Error onto singleton Lease close RuntimeException");
        int closesBeforeLeaseRetry = singleLeaseBinding[0].closes;
        boolean singleLeaseRetryBlocked = false;
        try {
            GmsProviderRuntime.acquire("auth.singlelease", true);
        } catch (IllegalStateException expected) {
            singleLeaseRetryBlocked = (expected != singletonLeaseCloseRt);
        }
        check(singleLeaseRetryBlocked && singleLeaseBinding[0].closes == closesBeforeLeaseRetry + 1,
                "15f10b parked Lease T1 retry stayed recoverable");
        singleLeaseBinding[0].failCloseRuntime = null;
        ContentProviderHolder hSingleLeaseRec = GmsProviderRuntime.acquire("auth.singlelease", true);
        check(hSingleLeaseRec != null && hSingleLeaseRec.connection != null
                        && singleLeaseBinding[0].closes == closesBeforeLeaseRetry + 2,
                "15f10b parked Lease singleton close RuntimeException recovered after close cleared");
        check(GmsProviderRuntime.remove(hSingleLeaseRec.connection, true), "15f10b release hSingleLeaseRec");

        // 15d30. Codex A3: 10 old-gen reusers pass resolve() before upgrade; as new-gen runs requireAuthorityOwnerCurrent,
        // old-gen reusers commit advancing reuseSeq. retireConnectionIfOnAndSeq MUST enter the commit gate and drain
        // all in-flight old-gen reuses in a single pass instead of returning 0 on reuseSeq drift and throwing false ISE.
        GmsProviderDirectory.Resolved d30Old = makeResolved("auth.other", "com.google.android.gsf", 20010053, 960L);
        GmsProviderDirectory.Resolved d30New = makeResolved("auth.other", "com.google.android.gsf", 20010053, 961L);
        GmsProviderDirectory.map.put("auth.other", d30Old);
        ContentProviderHolder hD30Old = GmsProviderRuntime.acquire("auth.other", true);
        final int d30Count = 10;
        final var d30AllReady = new java.util.concurrent.CountDownLatch(d30Count);
        final var d30AllowCommit = new java.util.concurrent.CountDownLatch[d30Count];
        final var d30Committed = new java.util.concurrent.CountDownLatch[d30Count];
        for (int i = 0; i < d30Count; i++) {
            d30AllowCommit[i] = new java.util.concurrent.CountDownLatch(1);
            d30Committed[i] = new java.util.concurrent.CountDownLatch(1);
        }
        final Thread[] d30OldThreads = new Thread[d30Count];
        final ContentProviderHolder[] d30OldHolders = new ContentProviderHolder[d30Count];
        final Thread[] d30NewThreadRef = new Thread[1];
        final var d30NewResolveCalls = new java.util.concurrent.atomic.AtomicInteger(0);
        final ContentProviderHolder[] d30NewHolder = new ContentProviderHolder[1];
        final Throwable[] d30NewErr = new Throwable[1];
        GmsProviderDirectory.onAfterResolve = () -> {
            Thread cur = Thread.currentThread();
            if (cur == d30NewThreadRef[0]) {
                int k = d30NewResolveCalls.getAndIncrement();
                if (k < d30Count) {
                    d30AllowCommit[k].countDown();
                    try { d30Committed[k].await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                }
                return;
            }
            for (int i = 0; i < d30Count; i++) {
                if (cur == d30OldThreads[i]) {
                    d30AllReady.countDown();
                    try { d30AllowCommit[i].await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                    return;
                }
            }
        };
        try {
            for (int i = 0; i < d30Count; i++) {
                final int idx = i;
                d30OldThreads[i] = new Thread(() -> {
                    try {
                        d30OldHolders[idx] = GmsProviderRuntime.acquire("auth.other", true, d30Old);
                    } catch (Throwable ignored) {
                    } finally {
                        d30Committed[idx].countDown();
                    }
                });
                d30OldThreads[i].setDaemon(true);
                d30OldThreads[i].start();
            }
            check(d30AllReady.await(3, java.util.concurrent.TimeUnit.SECONDS),
                    "15d30 all 10 old-gen reusers passed resolve() and paused before commit");
            GmsProviderDirectory.map.put("auth.other", d30New);
            Thread d30NewThread = new Thread(() -> {
                try {
                    d30NewHolder[0] = GmsProviderRuntime.acquire("auth.other", true, d30New);
                } catch (Throwable t) {
                    d30NewErr[0] = t;
                }
            });
            d30NewThreadRef[0] = d30NewThread;
            d30NewThread.setDaemon(true);
            d30NewThread.start();
            long d30Spins = 0;
            while (d30NewThread.isAlive() && d30NewThread.getState() != Thread.State.WAITING
                    && ++d30Spins < 10_000_000L) {
                Thread.yield();
            }
            // Release remaining old-gen reusers once new-gen enters retireConnectionIfOnAndSeq gate (or finished).
            for (int i = 0; i < d30Count; i++) d30AllowCommit[i].countDown();
            d30NewThread.join(3000);
            for (int i = 0; i < d30Count; i++) d30OldThreads[i].join(3000);
        } finally {
            GmsProviderDirectory.onAfterResolve = null;
            for (int i = 0; i < d30Count; i++) d30AllowCommit[i].countDown();
        }
        check(d30NewErr[0] == null && d30NewHolder[0] != null && d30NewHolder[0].connection != hD30Old.connection,
                "15d30 cross-gen retire drained 10 concurrent old-gen reuses without false Provider reuse contention");
        check(GmsProviderRuntime.remove(d30NewHolder[0].connection, true), "15d30 release d30NewHolder");

        // 15d31. Codex A1: B passes off-lock requireAuthorityOwnerCurrent and pauses before retireConnectionIfOnAndSeq;
        // authority switches back to A and a positive ref(+1,0) COMPLETES (all active counts back to 0).
        // Because positive ref(+1,0) increments reuseSeq, B MUST enter gate + post-wait recheck and reject without killing A.
        GmsProviderDirectory.Resolved d31A = makeResolved("auth.other", "com.google.android.gsf", 20010053, 962L);
        GmsProviderDirectory.Resolved d31B = makeResolved("auth.other", "com.google.android.gsf", 20010053, 963L);
        GmsProviderDirectory.map.put("auth.other", d31A);
        ContentProviderHolder hD31A = GmsProviderRuntime.acquire("auth.other", true);
        var bD31A = tx.bindings.get(tx.bindings.size() - 1);
        GmsProviderDirectory.map.put("auth.other", d31B);
        final var d31BPaused = new java.util.concurrent.CountDownLatch(1);
        final var d31BResume = new java.util.concurrent.CountDownLatch(1);
        final Thread[] d31BRef = new Thread[1];
        final Throwable[] d31BErr = new Throwable[1];
        final int[] d31BResolveCount = {0};
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == d31BRef[0] && ++d31BResolveCount[0] == 1) {
                GmsProviderDirectory.onAfterResolve = null;
                d31BPaused.countDown();
                try { d31BResume.await(3, java.util.concurrent.TimeUnit.SECONDS); }
                catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
        };
        Thread d31BThread = new Thread(() -> {
            try { GmsProviderRuntime.acquire("auth.other", true, d31B); }
            catch (Throwable t) { d31BErr[0] = t; }
        });
        d31BRef[0] = d31BThread;
        d31BThread.setDaemon(true);
        d31BThread.start();
        check(d31BPaused.await(3, java.util.concurrent.TimeUnit.SECONDS),
                "15d31 B paused right before retireConnectionIfOnAndSeq");
        // Roll back to A and COMPLETE a positive ref(+1,0) so activeHandleChecks returns to 0 while reuseSeq advances.
        GmsProviderDirectory.map.put("auth.other", d31A);
        check(GmsProviderRuntime.ref(hD31A.connection, 1, 0), "15d31 A positive ref(+1,0) completed");
        d31BResume.countDown();
        d31BThread.join(3000);
        check(d31BErr[0] instanceof SecurityException && bD31A.alive && bD31A.closes == 0,
                "15d31 stale B after completed A->B->A positive ref(+1,0) did NOT kill healthy A lease");
        check(GmsProviderRuntime.remove(hD31A.connection, true), "15d31 release ref");
        check(GmsProviderRuntime.remove(hD31A.connection, true), "15d31 release hD31A");

        // 15d32. Codex A2: T1 winner cleanly closes & removes old retiring connection; before result check, a successor
        // connection on the same authority enters normal close (retiring=true, retryingClose=true). T1 winner MUST check
        // whether its own retiring object is still in connections (not findRetiring(authority)) and wait instead of throwing ISE.
        GmsProviderDirectory.map.put("auth.t1succ", makeResolved("auth.t1succ", "com.google.android.gsf", 20010053, 964L));
        ContentProviderHolder hT1SuccOld = GmsProviderRuntime.acquire("auth.t1succ", true);
        var bT1SuccOld = tx.bindings.get(tx.bindings.size() - 1);
        bT1SuccOld.failClose = true;
        boolean t1SuccInitFailed = false;
        try { GmsProviderRuntime.remove(hT1SuccOld.connection, true); }
        catch (IllegalStateException expected) { t1SuccInitFailed = true; }
        check(t1SuccInitFailed, "15d32 initial remove left hT1SuccOld stuck retiring");
        bT1SuccOld.failClose = false;
        final var succInserted = new java.util.concurrent.CountDownLatch(1);
        final IBinder succToken = new Binder();
        final ContentProviderHolder[] t1SuccHolder = new ContentProviderHolder[1];
        final Throwable[] t1SuccErr = new Throwable[1];
        try {
            var connsField = GmsProviderRuntime.class.getDeclaredField("connections");
            connsField.setAccessible(true);
            @SuppressWarnings("unchecked")
            java.util.Map<IBinder, Object> connsMap = (java.util.Map<IBinder, Object>) connsField.get(null);
            Class<?> connCls = Class.forName("adapter.contentprovider.GmsProviderRuntime$Connection");
            var ctor = connCls.getDeclaredConstructor(String.class, IBinder.class, String.class,
                    D2ProviderClient.Lease.class, boolean.class);
            ctor.setAccessible(true);
            Object succConn = ctor.newInstance("auth.t1succ", succToken, "succ-id", null, Boolean.TRUE);
            var retiringF = connCls.getDeclaredField("retiring");
            var retryingCloseF = connCls.getDeclaredField("retryingClose");
            retiringF.setAccessible(true);
            retryingCloseF.setAccessible(true);
            retiringF.setBoolean(succConn, true);
            retryingCloseF.setBoolean(succConn, true);
            bT1SuccOld.onClose = () -> {
                bT1SuccOld.onClose = null;
                synchronized (connsMap) {
                    connsMap.put(succToken, succConn);
                }
                succInserted.countDown();
            };
            Thread t1SuccWinner = new Thread(() -> {
                try { t1SuccHolder[0] = GmsProviderRuntime.acquire("auth.t1succ", true); }
                catch (Throwable t) { t1SuccErr[0] = t; }
            });
            t1SuccWinner.setDaemon(true);
            t1SuccWinner.start();
            check(succInserted.await(3, java.util.concurrent.TimeUnit.SECONDS),
                    "15d32 successor closing connection present as T1 winner finishes old close");
            long succSpins = 0;
            while (t1SuccWinner.isAlive() && t1SuccWinner.getState() != Thread.State.WAITING
                    && ++succSpins < 10_000_000L) {
                Thread.yield();
            }
            synchronized (connsMap) {
                connsMap.remove(succToken);
                connsMap.notifyAll();
            }
            t1SuccWinner.join(3000);
        } catch (ReflectiveOperationException roe) {
            throw new AssertionError("15d32 reflection setup failed", roe);
        }
        check(t1SuccErr[0] == null && t1SuccHolder[0] != null && t1SuccHolder[0].connection != hT1SuccOld.connection,
                "15d32 T1 winner waited for successor normal close instead of throwing false Retiring provider close pending");
        check(GmsProviderRuntime.remove(t1SuccHolder[0].connection, true), "15d32 release t1SuccHolder");

        // 15d33. Codex A1: During off-lock BMS recheck of reuse (after 1st handle(), activeHandleChecks==0), another thread
        // runs 12 consecutive normal remove()+acquire() cycles replacing the slot with brand-new same-gen Connections.
        // Because each iteration observes a new Connection (real slot turnover, not same-connection spin), reuse MUST NOT
        // exhaust a fixed retry budget and throw false Provider reuse contention.
        GmsProviderDirectory.Resolved d33Res = makeResolved("auth.turnover", "com.google.android.gsf", 20010053, 965L);
        GmsProviderDirectory.map.put("auth.turnover", d33Res);
        final ContentProviderHolder[] d33Cur = {GmsProviderRuntime.acquire("auth.turnover", true)};
        final int d33Turnovers = 12;
        final var d33Paused = new java.util.concurrent.CountDownLatch[d33Turnovers];
        final var d33Resume = new java.util.concurrent.CountDownLatch[d33Turnovers];
        for (int i = 0; i < d33Turnovers; i++) {
            d33Paused[i] = new java.util.concurrent.CountDownLatch(1);
            d33Resume[i] = new java.util.concurrent.CountDownLatch(1);
        }
        final var d33Step = new java.util.concurrent.atomic.AtomicInteger(0);
        final Thread[] d33ReuserRef = new Thread[1];
        final ContentProviderHolder[] d33ReuserHolder = new ContentProviderHolder[1];
        final Throwable[] d33ReuserErr = new Throwable[1];
        GmsProviderDirectory.onAfterResolve = () -> {
            if (Thread.currentThread() == d33ReuserRef[0]) {
                int idx = d33Step.getAndIncrement();
                if (idx < d33Turnovers) {
                    d33Paused[idx].countDown();
                    try { d33Resume[idx].await(3, java.util.concurrent.TimeUnit.SECONDS); }
                    catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
                }
            }
        };
        try {
            Thread d33Reuser = new Thread(() -> {
                try {
                    d33ReuserHolder[0] = GmsProviderRuntime.acquire("auth.turnover", true, d33Res);
                } catch (Throwable t) {
                    d33ReuserErr[0] = t;
                } finally {
                    for (int i = 0; i < d33Turnovers; i++) d33Paused[i].countDown();
                }
            });
            d33ReuserRef[0] = d33Reuser;
            d33Reuser.setDaemon(true);
            d33Reuser.start();
            for (int i = 0; i < d33Turnovers; i++) {
                check(d33Paused[i].await(3, java.util.concurrent.TimeUnit.SECONDS),
                        "15d33 reuser paused in off-lock BMS recheck step " + i);
                if (d33ReuserErr[0] != null || !d33Reuser.isAlive()) break;
                check(GmsProviderRuntime.remove(d33Cur[0].connection, true), "15d33 normal remove old connection");
                d33Cur[0] = GmsProviderRuntime.acquire("auth.turnover", true);
                d33Resume[i].countDown();
            }
            for (int i = 0; i < d33Turnovers; i++) d33Resume[i].countDown();
            d33Reuser.join(3000);
        } finally {
            GmsProviderDirectory.onAfterResolve = null;
            for (int i = 0; i < d33Turnovers; i++) d33Resume[i].countDown();
        }
        check(d33ReuserErr[0] == null && d33ReuserHolder[0] != null
                        && d33ReuserHolder[0].connection == d33Cur[0].connection
                        && d33Step.get() == d33Turnovers + 1,
                "15d33 healthy reuse survived 12 consecutive normal remove()+reopen turnovers without false Provider reuse contention");
        check(GmsProviderRuntime.remove(d33ReuserHolder[0].connection, true), "15d33 release d33ReuserHolder");
        check(GmsProviderRuntime.remove(d33Cur[0].connection, true), "15d33 release d33Cur");

        // 15d34a. Codex A1: While cross-gen B has claimed normal retirement of healthy A (retiring=true, retryingClose=true,
        // !closeUncertain) and is executing A.close() off-lock, A's existing holder calling ref(oldToken, -1, +1) MUST wait
        // for B's normal close to complete and return false cleanly instead of throwing Provider cleanup pending.
        GmsProviderDirectory.Resolved d34A = makeResolved("auth.other", "com.google.android.gsf", 20010053, 966L);
        GmsProviderDirectory.Resolved d34B = makeResolved("auth.other", "com.google.android.gsf", 20010053, 967L);
        GmsProviderDirectory.map.put("auth.other", d34A);
        ContentProviderHolder hD34A = GmsProviderRuntime.acquire("auth.other", true);
        var bD34A = tx.bindings.get(tx.bindings.size() - 1);
        final var d34CloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var d34CloseRelease = new java.util.concurrent.CountDownLatch(1);
        bD34A.onClose = () -> {
            bD34A.onClose = null;
            d34CloseEntered.countDown();
            try { d34CloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        GmsProviderDirectory.map.put("auth.other", d34B);
        final ContentProviderHolder[] d34BHolder = new ContentProviderHolder[1];
        final Throwable[] d34BErr = new Throwable[1];
        Thread d34BThread = new Thread(() -> {
            try { d34BHolder[0] = GmsProviderRuntime.acquire("auth.other", true, d34B); }
            catch (Throwable t) { d34BErr[0] = t; }
        });
        d34BThread.setDaemon(true);
        d34BThread.start();
        check(d34CloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS),
                "15d34a cross-gen B entered off-lock normal close of A");
        final boolean[] d34RefRes = {true};
        final Throwable[] d34RefErr = new Throwable[1];
        Thread d34RefThread = new Thread(() -> {
            try { d34RefRes[0] = GmsProviderRuntime.ref(hD34A.connection, -1, 1); }
            catch (Throwable t) { d34RefErr[0] = t; }
        });
        d34RefThread.setDaemon(true);
        d34RefThread.start();
        long d34Spins = 0;
        while (d34RefThread.isAlive() && d34RefThread.getState() != Thread.State.WAITING
                && ++d34Spins < 5_000_000L) {
            Thread.yield();
        }
        d34CloseRelease.countDown();
        d34RefThread.join(3000);
        d34BThread.join(3000);
        check(d34RefErr[0] == null && !d34RefRes[0] && d34BErr[0] == null && d34BHolder[0] != null,
                "15d34a ref(-1,+1) waited for cross-gen normal close and returned false instead of throwing Provider cleanup pending");
        check(GmsProviderRuntime.remove(d34BHolder[0].connection, true), "15d34a release d34BHolder");

        // 15d34b. Codex A1: Same cross-gen normal close window — A's existing holder calling final remove(oldToken, true)
        // MUST wait for B's normal close to complete and return true cleanly instead of throwing Provider cleanup pending.
        GmsProviderDirectory.Resolved d34bA = makeResolved("auth.other", "com.google.android.gsf", 20010053, 968L);
        GmsProviderDirectory.Resolved d34bB = makeResolved("auth.other", "com.google.android.gsf", 20010053, 969L);
        GmsProviderDirectory.map.put("auth.other", d34bA);
        ContentProviderHolder hD34bA = GmsProviderRuntime.acquire("auth.other", true);
        var bD34bA = tx.bindings.get(tx.bindings.size() - 1);
        final var d34bCloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var d34bCloseRelease = new java.util.concurrent.CountDownLatch(1);
        bD34bA.onClose = () -> {
            bD34bA.onClose = null;
            d34bCloseEntered.countDown();
            try { d34bCloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        GmsProviderDirectory.map.put("auth.other", d34bB);
        final ContentProviderHolder[] d34bBHolder = new ContentProviderHolder[1];
        final Throwable[] d34bBErr = new Throwable[1];
        Thread d34bBThread = new Thread(() -> {
            try { d34bBHolder[0] = GmsProviderRuntime.acquire("auth.other", true, d34bB); }
            catch (Throwable t) { d34bBErr[0] = t; }
        });
        d34bBThread.setDaemon(true);
        d34bBThread.start();
        check(d34bCloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS),
                "15d34b cross-gen B entered off-lock normal close of A");
        final boolean[] d34bRemRes = {false};
        final Throwable[] d34bRemErr = new Throwable[1];
        Thread d34bRemThread = new Thread(() -> {
            try { d34bRemRes[0] = GmsProviderRuntime.remove(hD34bA.connection, true); }
            catch (Throwable t) { d34bRemErr[0] = t; }
        });
        d34bRemThread.setDaemon(true);
        d34bRemThread.start();
        long d34bSpins = 0;
        while (d34bRemThread.isAlive() && d34bRemThread.getState() != Thread.State.WAITING
                && ++d34bSpins < 5_000_000L) {
            Thread.yield();
        }
        d34bCloseRelease.countDown();
        d34bRemThread.join(3000);
        d34bBThread.join(3000);
        check(d34bRemErr[0] == null && d34bRemRes[0] && d34bBErr[0] == null && d34bBHolder[0] != null,
                "15d34b remove(oldToken,true) waited for cross-gen normal close and returned true instead of throwing Provider cleanup pending");
        check(GmsProviderRuntime.remove(d34bBHolder[0].connection, true), "15d34b release d34bBHolder");

        // 15d34c. Codex A2: died() recoverable RuntimeException close failure MUST set closeUncertain=true so a
        // subsequent T1 retry is NOT mistaken for a first-time normal close — concurrent ref(-1,+1) and remove()
        // MUST immediately fail with Provider cleanup pending instead of waiting for T1 close to finish.
        GmsProviderDirectory.map.put("auth.diedfail", makeResolved("auth.diedfail", "com.google.android.gsf", 20010053, 970L));
        ContentProviderHolder hD34c = GmsProviderRuntime.acquire("auth.diedfail", true);
        var bD34c = tx.bindings.get(tx.bindings.size() - 1);
        bD34c.failClose = true;
        boolean d34cDiedFailed = false;
        try { GmsProviderRuntime.died(hD34c.connection); }
        catch (IllegalStateException expected) { d34cDiedFailed = true; }
        check(d34cDiedFailed, "15d34c died() recoverable close failure threw");
        bD34c.failClose = false;
        final var d34cT1Entered = new java.util.concurrent.CountDownLatch(1);
        final var d34cT1Release = new java.util.concurrent.CountDownLatch(1);
        bD34c.onClose = () -> {
            bD34c.onClose = null;
            d34cT1Entered.countDown();
            try { d34cT1Release.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final ContentProviderHolder[] d34cAcqHolder = new ContentProviderHolder[1];
        final Throwable[] d34cAcqErr = new Throwable[1];
        Thread d34cAcqThread = new Thread(() -> {
            try { d34cAcqHolder[0] = GmsProviderRuntime.acquire("auth.diedfail", true); }
            catch (Throwable t) { d34cAcqErr[0] = t; }
        });
        d34cAcqThread.setDaemon(true);
        d34cAcqThread.start();
        check(d34cT1Entered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d34c T1 entered retry close after died() fail");
        final Throwable[] d34cRefErr = new Throwable[1];
        final Throwable[] d34cRemErr = new Throwable[1];
        Thread d34cRefThread = new Thread(() -> {
            try { GmsProviderRuntime.ref(hD34c.connection, -1, 1); }
            catch (Throwable t) { d34cRefErr[0] = t; }
        });
        Thread d34cRemThread = new Thread(() -> {
            try { GmsProviderRuntime.remove(hD34c.connection, true); }
            catch (Throwable t) { d34cRemErr[0] = t; }
        });
        d34cRefThread.setDaemon(true);
        d34cRemThread.setDaemon(true);
        d34cRefThread.start();
        d34cRemThread.start();
        long d34cSpins = 0;
        while (++d34cSpins < 5_000_000L) {
            boolean refDoneOrWait = !d34cRefThread.isAlive() || d34cRefThread.getState() == Thread.State.WAITING;
            boolean remDoneOrWait = !d34cRemThread.isAlive() || d34cRemThread.getState() == Thread.State.WAITING;
            if (refDoneOrWait && remDoneOrWait) break;
            Thread.yield();
        }
        d34cT1Release.countDown();
        d34cRefThread.join(3000);
        d34cRemThread.join(3000);
        d34cAcqThread.join(3000);
        check(d34cRefErr[0] instanceof IllegalStateException
                        && d34cRefErr[0].getMessage() != null && d34cRefErr[0].getMessage().contains("Provider cleanup pending")
                        && d34cRemErr[0] instanceof IllegalStateException
                        && d34cRemErr[0].getMessage() != null && d34cRemErr[0].getMessage().contains("Provider cleanup pending")
                        && d34cAcqErr[0] == null && d34cAcqHolder[0] != null,
                "15d34c died() recoverable close failure set closeUncertain so ref(-1,+1)/remove() during T1 immediately returned Provider cleanup pending");
        check(GmsProviderRuntime.remove(d34cAcqHolder[0].connection, true), "15d34c release d34cAcqHolder");

        // 15d34d. R11 (Codex R5 #4): Under OFF, a non-positive ref(-1,+1) encountering an in-flight died() close
        // MUST immediately throw IllegalStateException("Provider cleanup pending") matching main — MUST NOT wait.
        GmsProviderDirectory.map.put("auth.r11off", makeResolved("auth.r11off", "com.google.android.gsf", 20010053, 9701L));
        ContentProviderHolder hR11Off = GmsProviderRuntime.acquire("auth.r11off", true);
        var bR11Off = tx.bindings.get(tx.bindings.size() - 1);
        final var r11CloseEntered = new java.util.concurrent.CountDownLatch(1);
        final var r11CloseRelease = new java.util.concurrent.CountDownLatch(1);
        bR11Off.onClose = () -> {
            bR11Off.onClose = null;
            r11CloseEntered.countDown();
            try { r11CloseRelease.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        GmsM403Flags.contentEnabled = false;
        Thread r11DiedT = new Thread(() -> GmsProviderRuntime.died(hR11Off.connection));
        r11DiedT.setDaemon(true);
        r11DiedT.start();
        check(r11CloseEntered.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d34d died() paused inside close() under OFF");
        final Throwable[] r11RefErr = new Throwable[1];
        final boolean[] r11RefRes = {true};
        final var r11RefDone = new java.util.concurrent.CountDownLatch(1);
        Thread r11RefT = new Thread(() -> {
            try { r11RefRes[0] = GmsProviderRuntime.ref(hR11Off.connection, -1, 1); }
            catch (Throwable t) { r11RefErr[0] = t; }
            finally { r11RefDone.countDown(); }
        });
        r11RefT.setDaemon(true);
        r11RefT.start();
        boolean r11RefWaited = false;
        while (r11RefDone.getCount() > 0 && r11RefT.isAlive()) {
            if (r11RefT.getState() == Thread.State.WAITING) {
                r11RefWaited = true;
                break;
            }
            Thread.yield();
        }
        boolean r11DoneBeforeCloseReleased = r11RefDone.getCount() == 0 && !r11RefWaited;
        r11CloseRelease.countDown();
        r11RefT.join(3000);
        r11DiedT.join(3000);
        GmsM403Flags.contentEnabled = true;
        check(r11DoneBeforeCloseReleased && r11RefErr[0] instanceof IllegalStateException
                        && r11RefErr[0].getMessage() != null
                        && r11RefErr[0].getMessage().contains("Provider cleanup pending"),
                "15d34d OFF ref(-1,+1) during paused died() close immediately threw Provider cleanup pending without waiting");

        // 15d34e. Codex R6 A3 (R11): Under OFF, a non-positive ref(-1,+1) on an old token whose close is actively in
        // flight via T1 retry (retryingClose=true, retiring=false) MUST immediately throw
        // IllegalStateException("Provider cleanup pending") instead of returning true.
        GmsProviderDirectory.map.put("auth.r11t1off", makeResolved("auth.r11t1off", "com.google.android.gsf", 20010053, 9702L));
        ContentProviderHolder hR11T1 = GmsProviderRuntime.acquire("auth.r11t1off", true);
        var bR11T1 = tx.bindings.get(tx.bindings.size() - 1);
        bR11T1.alive = false;
        bR11T1.failClose = true;
        boolean r11T1SeedFailed = false;
        try {
            GmsProviderRuntime.ref(hR11T1.connection, 1, 0);
        } catch (IllegalStateException expected) {
            r11T1SeedFailed = true;
        }
        check(r11T1SeedFailed && bR11T1.closes == 1, "15d34e seeded closeUncertain via EOF ref close failure");
        bR11T1.failClose = false;
        final var r11T1CloseEnt = new java.util.concurrent.CountDownLatch(1);
        final var r11T1CloseRel = new java.util.concurrent.CountDownLatch(1);
        bR11T1.onClose = () -> {
            bR11T1.onClose = null;
            r11T1CloseEnt.countDown();
            try { r11T1CloseRel.await(3, java.util.concurrent.TimeUnit.SECONDS); }
            catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
        };
        final Throwable[] r11T1AcqErr = new Throwable[1];
        final ContentProviderHolder[] r11T1AcqHolder = new ContentProviderHolder[1];
        Thread r11T1AcqT = new Thread(() -> {
            try { r11T1AcqHolder[0] = GmsProviderRuntime.acquire("auth.r11t1off", true); }
            catch (Throwable t) { r11T1AcqErr[0] = t; }
        });
        r11T1AcqT.setDaemon(true);
        r11T1AcqT.start();
        check(r11T1CloseEnt.await(3, java.util.concurrent.TimeUnit.SECONDS), "15d34e T1 retry entered close()");
        GmsM403Flags.contentEnabled = false;
        Throwable r11T1RefErr = null;
        boolean r11T1RefRet = false;
        try {
            r11T1RefRet = GmsProviderRuntime.ref(hR11T1.connection, -1, 1);
        } catch (Throwable t) {
            r11T1RefErr = t;
        } finally {
            GmsM403Flags.contentEnabled = true;
            r11T1CloseRel.countDown();
        }
        r11T1AcqT.join(3000);
        check(!r11T1RefRet && r11T1RefErr instanceof IllegalStateException
                        && r11T1RefErr.getMessage() != null
                        && r11T1RefErr.getMessage().contains("Provider cleanup pending"),
                "15d34e OFF ref(-1,+1) during in-flight T1 retry close immediately threw Provider cleanup pending (A3)");
        check(r11T1AcqErr[0] == null && r11T1AcqHolder[0] != null && bR11T1.closes == 2,
                "15d34e T1 retry completed cleanly after release");
        check(GmsProviderRuntime.remove(r11T1AcqHolder[0].connection, true), "15d34e release r11T1AcqHolder");

        // 15e2. Codex A1: Unregistered token MUST return false BEFORE netDelta overflow check (both ON and OFF),
        // preserving ActivityManagerAdapter fallback when providersWereUsed() stays true after D2/m403 OFF.
        boolean unkOnNeg = true, unkOnPos = true, unkOffNeg = true;
        Throwable unkErr = null;
        try {
            unkOnNeg = GmsProviderRuntime.ref(new Binder(), Integer.MIN_VALUE, -1);
            unkOnPos = GmsProviderRuntime.ref(new Binder(), Integer.MAX_VALUE, 1);
            GmsM403Flags.contentEnabled = false;
            unkOffNeg = GmsProviderRuntime.ref(new Binder(), Integer.MIN_VALUE, -1);
        } catch (Throwable t) {
            unkErr = t;
        } finally {
            GmsM403Flags.contentEnabled = true;
        }
        check(unkErr == null && !unkOnNeg && !unkOnPos && !unkOffNeg,
                "15e2 unknown token with overflowing ref deltas returned false instead of throwing before lookup");

        System.out.println("M2_LEASE_DEDUP_PASS checks=" + checks + " opens=" + tx.opens);
    }
}
"""


def run_case(jdk, originals, mutation=None):
    texts = dict(originals)
    if mutation is not None:
        name, rel, old, new, _expect = mutation
        if texts[rel].count(old) != 1:
            return False, f"BADPAT {name} count={texts[rel].count(old)}"
        texts[rel] = texts[rel].replace(old, new, 1)

    with tempfile.TemporaryDirectory(prefix="m2-lease-dedup-") as td:
        td = Path(td)
        src = td / "src"
        cls = td / "cls"
        cls.mkdir()
        for rel, body in STUBS.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        pkg_map = {
            RUNTIME: "adapter/contentprovider/GmsProviderRuntime.java",
            CLIENT: "adapter/contentprovider/D2ProviderClient.java",
            TRANSPORT: "adapter/activity/D2HandleTransport.java",
            ROUTER: "adapter/activity/D2ServiceRouter.java",
            IDENTITY: "adapter/packagemanager/BmsInstallationIdentity.java",
        }
        for orig, dst in pkg_map.items():
            p = src / dst
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texts[orig])
        drv = src / "adapter/contentprovider/M2LeaseDedupDriver.java"
        drv.write_text(DRIVER)

        java_files = [str(p) for p in sorted(src.rglob("*.java"))]
        comp = subprocess.run([str(jdk / "javac"), "-d", str(cls)] + java_files, capture_output=True, text=True)
        if comp.returncode != 0:
            return False, f"COMPILE_FAIL: {comp.stderr[-1200:]}"
        try:
            proc = subprocess.run(
                [str(jdk / "java"), "-cp", str(cls), "adapter.contentprovider.M2LeaseDedupDriver"],
                capture_output=True, text=True, timeout=15,
            )
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT"
        out = (proc.stdout + proc.stderr).strip()
        if proc.returncode < 0:
            return False, f"SIGNAL {-proc.returncode}"
        if proc.returncode == 0:
            if "M2_LEASE_DEDUP_PASS " in proc.stdout:
                return True, out
            return False, f"ZERO_RC_NO_PASS: {out[:400]}"
        headlines = [
            ln.strip() for ln in proc.stderr.splitlines()
            if ln.strip().startswith('Exception in thread "main"')
        ]
        if not headlines:
            return False, f"NON_ASSERT_FAIL rc={proc.returncode}: {out[:400]}"
        headline = headlines[0]
        if not any(tok in headline for tok in ("AssertionError", "SecurityException", "IllegalStateException")):
            return False, f"NON_ASSERT_FAIL rc={proc.returncode}: {headline[:400]}"
        return False, headline


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()

    originals = {rel: (args.source_root / rel).read_text() for rel in REAL_FILES}
    if mutanchors is not None and mutanchors.only():
        for name, rel, old, _new, _expect in MUTANTS:
            mutanchors.check(name, originals[rel], old)
        mutanchors.done(len(MUTANTS))
        return 0

    jdk = hostreq.jdk_bin("host_p27_m2_provider_lease_dedup_test.py")
    ok, msg = run_case(jdk, originals)
    print(msg)
    if not ok:
        return 1
    if args.selftest_mutations:
        survived = 0
        for mut in MUTANTS:
            m_ok, m_msg = run_case(jdk, originals, mut)
            expect = mut[4]
            if m_msg.startswith(("BADPAT", "COMPILE_FAIL", "TIMEOUT", "SIGNAL", "ZERO_RC_NO_PASS", "NON_ASSERT_FAIL")):
                print(f"MUTATION ERROR {mut[0]}: {m_msg}")
                survived += 1
            elif m_ok:
                print(f"MUTATION SURVIVED {mut[0]}")
                survived += 1
            elif expect not in m_msg:
                print(f"MUTATION WRONG_KILL {mut[0]}: expected {expect!r}, got {m_msg}")
                survived += 1
            else:
                print(f"MUTATION KILLED {mut[0]} <- {m_msg}")
        print(f"M2_LEASE_DEDUP_MUTANTS killed={len(MUTANTS) - survived}/{len(MUTANTS)}")
        if survived:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
