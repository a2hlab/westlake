/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.contentprovider;

import java.util.Objects;
import java.util.function.BooleanSupplier;

/** Completion admission is rechecked after blocking metadata and immediately before the callback. */
public final class OwnSyncCompletion<R> implements OwnSyncThreads.Work<Boolean> {
    @FunctionalInterface public interface Finish<R> { void deliver(R result) throws Exception; }
    private final BooleanSupplier revoked;
    private final Runnable requireCurrent;
    private final R result;
    private final Finish<R> finish;
    public OwnSyncCompletion(BooleanSupplier revoked,Runnable requireCurrent,R result,Finish<R> finish) {
        this.revoked=Objects.requireNonNull(revoked);this.requireCurrent=Objects.requireNonNull(requireCurrent);
        this.result=Objects.requireNonNull(result);this.finish=Objects.requireNonNull(finish);
    }
    @Override public OwnSyncThreads.Outcome<Boolean> run(OwnSyncThreads.Cancellation cancellation) throws Exception {
        cancellation.check();
        if(revoked.getAsBoolean())throw new IllegalStateException("SYNC_COMPLETION_REVOKED");
        requireCurrent.run();
        cancellation.check();
        if(revoked.getAsBoolean())throw new IllegalStateException("SYNC_COMPLETION_REVOKED");
        // This is the callback admission boundary. A callback already entered cannot be withdrawn.
        finish.deliver(result);
        cancellation.check();
        if(revoked.getAsBoolean())throw new IllegalStateException("SYNC_COMPLETION_REVOKED_AFTER_CALLBACK");
        return OwnSyncThreads.Outcome.completed(Boolean.TRUE);
    }
    @Override public void cancel(Thread thread) { thread.interrupt(); }
}
