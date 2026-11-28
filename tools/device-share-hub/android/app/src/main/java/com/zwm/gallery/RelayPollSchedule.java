package com.zwm.gallery;

/** Monotonic-clock deadlines for the presence worker. */
final class RelayPollSchedule {
    private long heartbeatAt = -1, peersAt = -1, inboxAt = -1;
    private boolean peerWakePending;

    boolean heartbeat(long now, boolean socket) {
        if (!due(heartbeatAt, now, socket ? 60_000 : 12_000)) return false;
        heartbeatAt = now;
        return true;
    }

    boolean peers(long now, boolean socket, boolean wake, boolean busy) {
        peerWakePending |= wake;
        if (busy || (!due(peersAt, now, socket ? 15_000 : 1_500)
                && !(peerWakePending && due(peersAt, now, 300)))) return false;
        peersAt = now;
        peerWakePending = false;
        return true;
    }

    boolean inbox(long now, boolean socket, boolean wake) {
        if (!wake && !due(inboxAt, now, socket ? 45_000 : 8_000)) return false;
        inboxAt = now;
        return true;
    }

    void receivingDisabled() {
        peersAt = inboxAt = -1;
        peerWakePending = false;
    }

    static long backoff(int failures) {
        return Math.min(60_000L, 5_000L << Math.min(4, failures));
    }

    private static boolean due(long last, long now, long interval) {
        return last < 0 || now - last >= interval;
    }
}
