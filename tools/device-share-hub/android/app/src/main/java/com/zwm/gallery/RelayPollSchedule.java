package com.zwm.gallery;

/** Monotonic-clock deadlines for the presence worker. */
final class RelayPollSchedule {
    private long heartbeatAt = -1, peersAt = -1, inboxAt = -1;
    private boolean peerWakePending;

    boolean heartbeat(long now, boolean socket) {
        if (!due(heartbeatAt, now, socket ? 300_000 : 90_000)) return false;
        heartbeatAt = now;
        return true;
    }

    boolean peers(long now, boolean socket, boolean wake, boolean busy) {
        peerWakePending |= wake;
        if (busy || (!due(peersAt, now, socket ? 300_000 : 30_000)
                && !(peerWakePending && due(peersAt, now, 300)))) return false;
        peersAt = now;
        peerWakePending = false;
        return true;
    }

    boolean inbox(long now, boolean socket, boolean wake) {
        if (!wake && !due(inboxAt, now, socket ? 300_000 : 60_000)) return false;
        inboxAt = now;
        return true;
    }

    void receivingDisabled() {
        peersAt = inboxAt = -1;
        peerWakePending = false;
    }

    static long backoff(int failures) {
        return Math.min(900_000L, 15_000L << Math.min(6, failures));
    }

    private static boolean due(long last, long now, long interval) {
        return last < 0 || now - last >= interval;
    }
}
