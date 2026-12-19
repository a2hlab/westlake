# Host boundaries

`host_d2_listener_collision_test.py` compiles the full production retry, collision owner,
Unix socket, wire/channel and transport sources. It compiles the exact production
start/startLocked/stop, listener-admission, Android register, provider publish and native
exit callback method bodies. Unrelated Android objects, BMS record acquisition, AppMgr
RPC results and final exit delivery are explicit fixtures. The host accept loop consumes
sockets and supports a queue hold; it is not the production service dispatcher.

All sockets are real Linux abstract Unix stream sockets. The retiring incumbent is a
separate JVM. Delayed release starts at the first authoritative lookup following a real
bind collision, avoiding a cold JVM accidentally missing the collision. Native accept
readiness is confirmed by the held FD-user count before stop controls and the hangup
mutant. A held FD user makes repeated unverified shutdown deterministic. The shared-UID
freshness control changes the BMS generation during the strict native proof boundary.

No fixture represents real OH BMS/AppMgr/SELinux or end-to-end Binder execution. No
publications or success outcomes are substituted in the changed production path.
Mutants must compile and fail a named `CONTRACT` assertion; compiler/runtime crashes are
not credited. Child argv, original dual streams and actual child rc are retained.
Subprocesses receive only the environment whitelist recorded in each argv receipt.

The deferred SERVICE control runs the production `acceptOnListener` body and actual
D2 SERVICE admission/publication protocol. A scheduling-only hook in the host JNI copy
pauses a final empty HELLO_ACK immediately before the real send syscall; no authority
or error gate is replaced. Stop must shut down that same accepted socket, including
when `BIND_ACCEPTED` has already handed publication to another worker. The local-service
retirement control compiles the exact production `beginServiceBind` and current-owner
body with a held manager boundary, and verifies the recheck after the monitor wait.
Mutants must fail their own exact expected CONTRACT assertion; unrelated fixture
assertions are not credited. Relative output roots are resolved; reused roots preserve
the old RESULT bytes under a previous name and write a current FAIL without rerunning.

R2 no longer treats a one-entry UID index as a complete membership proof. Every incumbent
requires strict process proof; absent exiting-process authority denies. The new singleton
index fixture faithfully supplies one indexed member while strict process proof fails.
Register-stop blocks the actual endpoint map monitor, then retires before the real map commit.
Publish-stop pauses only after the actual registration returns, retires, then resumes the real
provider commit. Actual Published.close is compiled too, so rollback must remove that exact
uncommitted registration. Kernel-self/foreign controls also traverse the real retry entry;
the foreign case explicitly injects the caller UID boundary, not an actual second OS user.

Post-state-read/pre-map scheduling hooks check lock identity and lock-owner thread using
ThreadMXBean; replacing the state monitor with another monitor must fail. The early-provider
control invokes the actual registered factory before provider commit: it must not obtain a
Binder or touch the provider handle boundary. Only a successful publication map commit activates
that factory. This is not a full Android Binder/provider write; the leaf provider and BMS are
explicit fixtures, and the real production factory/handle gating is compiled unchanged.

Formal main integration retains its existing Semaphore(16) admission and four authentication workers. The production accept/retirement callback is compiled with main's seven-argument accept API; the 24-disconnect control exceeds the retained global quota and verifies recycling. No exploration-only idle-session pool is imported.
