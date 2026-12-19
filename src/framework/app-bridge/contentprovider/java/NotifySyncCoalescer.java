/*
 * Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0
 * Semantics informed by westlake ee600dadb4f2cd2750a79657b5ba3b228ca82c30
 * (Apache-2.0) and AOSP SyncManager.scheduleLocalSync: 30s after FIRST change.
 */
package adapter.contentprovider;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;

/** Coalesces authority notifications; the coordinator rechecks account/auto/master at dispatch. */
public final class NotifySyncCoalescer {
    public static final long DELAY_NANOS = TimeUnit.SECONDS.toNanos(30);
    public static final class Scope {
        public final int user;
        public final int uid;
        public final long generation;
        public final String packageName;
        public final String authority;
        public Scope(int user, int uid, long generation, String packageName, String authority) {
            if (user < 0 || uid < 0 || generation <= 0 || packageName == null || packageName.isEmpty()
                    || authority == null || authority.isEmpty()) throw new IllegalArgumentException("Incomplete notify identity");
            this.user=user; this.uid=uid; this.generation=generation;
            this.packageName=packageName; this.authority=authority;
        }
        @Override public boolean equals(Object other) {
            if (!(other instanceof Scope)) return false;
            Scope s=(Scope)other;
            return user==s.user && uid==s.uid && generation==s.generation
                    && packageName.equals(s.packageName) && authority.equals(s.authority);
        }
        @Override public int hashCode() { return Objects.hash(user, uid, generation, packageName, authority); }
    }
    private final Map<Scope,Long> pending = new LinkedHashMap<>();
    private final LongSupplier clock;
    private final int capacity;
    public NotifySyncCoalescer(int capacity, LongSupplier clock) {
        if (capacity < 1 || capacity > 4096) throw new IllegalArgumentException("Invalid notify capacity");
        this.capacity=capacity; this.clock=Objects.requireNonNull(clock);
    }
    /** Only a trusted, authorized NOTIFY_SYNC_TO_NETWORK caller may reach this method. */
    public synchronized void record(Scope scope) {
        Objects.requireNonNull(scope);
        if (pending.containsKey(scope)) return; // Later changes do not move the first deadline.
        if (pending.size() >= capacity) throw new RejectedExecutionException("Notify sync capacity reached");
        pending.put(scope, clock.getAsLong() + DELAY_NANOS);
    }
    /** No application or transport code runs under the coalescer lock. */
    public synchronized List<Scope> takeDue() {
        long now=clock.getAsLong(); List<Scope> ready=new ArrayList<>();
        java.util.Iterator<Map.Entry<Scope,Long>> iterator=pending.entrySet().iterator();
        while (iterator.hasNext()) {
            Map.Entry<Scope,Long> entry=iterator.next();
            if (now-entry.getValue() >= 0) { ready.add(entry.getKey()); iterator.remove(); }
        }
        return ready;
    }
    public synchronized void cancel(Scope scope) { pending.remove(scope); }
    public synchronized void clear() { pending.clear(); }
    public synchronized int pendingCount() { return pending.size(); }
}
