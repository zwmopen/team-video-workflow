package com.zwm.gallery;

import org.junit.Test;
import static org.junit.Assert.*;

public final class RelayPollScheduleTest {
    @Test public void eventWakesImmediatelyAndIdleDiscoveryDrops() {
        RelayPollSchedule plan = new RelayPollSchedule();
        int peer = 0, inbox = 0, heartbeat = 0;
        for (long now = 0; now < 3_600_000; now += 1_500) {
            if (plan.peers(now, true, false, false)) peer++;
            if (plan.inbox(now, true, false)) inbox++;
            if (plan.heartbeat(now, true)) heartbeat++;
        }
        assertEquals(240, peer);
        assertEquals(80, inbox);
        assertEquals(60, heartbeat);
        assertTrue(plan.peers(3_600_000, true, true, false));
        assertTrue(plan.inbox(3_600_000, true, true));
    }

    @Test public void fallbackAndQueuedWorkKeepTheirDeadlines() {
        RelayPollSchedule plan = new RelayPollSchedule();
        assertTrue(plan.peers(0, true, false, false));
        assertFalse(plan.peers(1_000, false, true, true));
        assertTrue(plan.peers(1_301, true, false, false));
        assertFalse(plan.peers(2_800, false, false, false));
        assertTrue(plan.peers(2_801, false, false, false));
        assertTrue(plan.heartbeat(0, true));
        assertTrue(plan.heartbeat(12_000, false));
        assertEquals(5_000, RelayPollSchedule.backoff(0));
        assertEquals(60_000, RelayPollSchedule.backoff(50));
    }
}
