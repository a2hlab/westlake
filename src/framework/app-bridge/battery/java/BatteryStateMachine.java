/*
 * BatteryStateMachine.java
 *
 * The rules of BatteryState (R-ADP-073) with the clock and the reads passed in, so tool/tests/host_battery_test.py
 * runs them -- interleaved readers included.  No Android types.
 *
 * A read is two steps around the IPC, which runs outside the lock: begin() says whether to read (no update younger
 * than CACHE_MS, no failed read younger than CACHE_MS) and hands out a ticket; finish(ticket, read) applies it.
 * Reads and events are ordered by these tickets (one counter, taken under the lock together with the clock), not by
 * the millisecond clock, so two things in the same millisecond still have an order:
 *   - a read whose ticket is older than the newest applied read's is dropped (two cache-miss readers: the older
 *     answer must not overwrite the newer one, and the read time never goes backwards);
 *   - a read is merged over the known state (one getter that failed keeps its last value instead of making the
 *     whole state unknown);
 *   - every event whose ticket is newer than the read's is applied over it again, in order (it is newer than what
 *     the read saw; several events in one read all count);
 *   - a failed read (null / empty) is remembered, so the next one waits CACHE_MS.
 * An event is merged over the last state (OH sends capacityLevel only when it changed) and logged with its time.
 * The sequence moves when the reported state changes.  The currents come only from a read: older than CACHE_MS,
 * they are left out (BatteryManager: MIN_VALUE), not served stale.
 */
package adapter.battery;

import java.util.ArrayDeque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.LongSupplier;

final class BatteryStateMachine {
    static final long CACHE_MS = 1000;
    /**
     * The event log only has to cover the reads in flight: an event matters to a read that began before it and has
     * not finished.  A read is one binder round trip per getter (milliseconds); 60 s / 64 events are far beyond any
     * real read, and an event older than that, or past the 64th, can no longer be newer than an unfinished read.
     */
    static final long EVENT_LOG_MS = 60_000;
    static final int EVENT_LOG_MAX = 64;
    static final String NOW_CURRENT = "nowCurrent", CURRENT_AVERAGE = "currentAverage";

    private static final class Event {
        final long ticket;
        final long at;
        final Map<String, Object> params;

        Event(long ticket, long at, Map<String, Object> params) {
            this.ticket = ticket;
            this.at = at;
            this.params = params;
        }
    }

    private final LongSupplier clock;
    /** One counter for reads and events: their order, independent of the clock's resolution. */
    private long order;
    /** Read ticket -> its start time, until finish(). */
    private final Map<Long, Long> inFlight = new HashMap<>();
    /** Ticket of the newest applied read (0: none). */
    private long readTicket;

    BatteryStateMachine(LongSupplier clock) {
        this.clock = clock;
    }

    private Map<String, Object> params = new LinkedHashMap<>();
    private BatteryLogic.Snapshot snapshot = BatteryLogic.Snapshot.NONE;
    /** Times (ms) of the last update (read or event), of the newest applied read's start, of the last failed read. */
    private long at = Long.MIN_VALUE, readAt = Long.MIN_VALUE, failedAt = Long.MIN_VALUE;
    private final ArrayDeque<Event> events = new ArrayDeque<>();
    private int sequence;

    /** begin() at the clock's now, read under the lock (so a ticket and its time are taken together). */
    synchronized long begin(boolean currents) {
        return begin(clock.getAsLong(), currents);
    }

    /** The ticket of a read to do now, or Long.MIN_VALUE when the cached state answers. */
    synchronized long begin(long now, boolean currents) {
        long last = currents ? readAt : at;
        if (last != Long.MIN_VALUE && now - last < CACHE_MS) return Long.MIN_VALUE;
        if (failedAt != Long.MIN_VALUE && now - failedAt < CACHE_MS) return Long.MIN_VALUE;
        long ticket = ++order;
        inFlight.put(ticket, now);
        return ticket;
    }

    /** Applies the read with this ticket (null / empty: it failed). */
    synchronized void finish(long ticket, Map<String, Object> read) {
        Long started = inFlight.remove(ticket);
        if (started == null) return;   // not a read in flight
        final long start = started;
        if (read == null || read.isEmpty()) {
            if (start > failedAt) failedAt = start;
            return;
        }
        if (ticket < readTicket) return;   // a newer read already applied
        Map<String, Object> m = new LinkedHashMap<>(params);
        m.putAll(read);
        if (!read.containsKey(NOW_CURRENT)) m.remove(NOW_CURRENT);       // the currents are this read's or none
        if (!read.containsKey(CURRENT_AVERAGE)) m.remove(CURRENT_AVERAGE);
        for (Event e : events) {
            if (e.ticket > ticket) m.putAll(e.params);
        }
        readTicket = ticket;
        readAt = start;
        apply(m, Math.max(start, at));
    }

    /** event() at the clock's now, read under the lock (an event's ticket and time are taken together). */
    synchronized BatteryLogic.Snapshot event(Map<String, Object> event) {
        return event(clock.getAsLong(), event);
    }

    /** A delivered event's params, at `now`: merged over the last state. */
    synchronized BatteryLogic.Snapshot event(long now, Map<String, Object> event) {
        events.addLast(new Event(++order, now, event));
        while (events.size() > EVENT_LOG_MAX || (!events.isEmpty() && now - events.peekFirst().at > EVENT_LOG_MS)) {
            events.removeFirst();
        }
        Map<String, Object> m = new LinkedHashMap<>(params);
        m.putAll(event);
        apply(m, Math.max(now, at));
        return snapshot;
    }

    private void apply(Map<String, Object> m, long when) {
        BatteryLogic.Snapshot s = new BatteryLogic.Snapshot(m);
        if (!s.sameState(snapshot)) sequence++;
        params = m;
        snapshot = s;
        at = when;
    }

    synchronized BatteryLogic.Snapshot snapshot(boolean currents) {
        return snapshot(clock.getAsLong(), currents);
    }

    /** The state; with `currents`, the currents only when the newest read is younger than CACHE_MS. */
    synchronized BatteryLogic.Snapshot snapshot(long now, boolean currents) {
        if (!currents || (readAt != Long.MIN_VALUE && now - readAt < CACHE_MS)) return snapshot;
        if (!params.containsKey(NOW_CURRENT) && !params.containsKey(CURRENT_AVERAGE)) return snapshot;
        Map<String, Object> m = new LinkedHashMap<>(params);
        m.remove(NOW_CURRENT);
        m.remove(CURRENT_AVERAGE);
        return new BatteryLogic.Snapshot(m);
    }

    synchronized int sequence() {
        return sequence;
    }

    /** For tests: how many events are kept. */
    synchronized int eventLogSize() {
        return events.size();
    }
}
