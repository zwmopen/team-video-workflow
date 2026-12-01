package com.zwm.gallery;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Delivers pull-ready notifications from the existing relay socket to active downloads. */
final class CatalogPullReadySignal {
    private static final ConcurrentMap<String, Set<Waiter>> WAITERS = new ConcurrentHashMap<>();

    private CatalogPullReadySignal() {}

    static Waiter register(String workspaceId, String pullId) {
        if (workspaceId == null || workspaceId.isEmpty() || pullId == null || pullId.isEmpty()) {
            throw new IllegalArgumentException("workspaceId and pullId are required");
        }
        String key = key(workspaceId, pullId);
        Waiter waiter = new Waiter(key);
        WAITERS.computeIfAbsent(key, ignored -> ConcurrentHashMap.newKeySet()).add(waiter);
        return waiter;
    }

    static void notifyReady(String workspaceId, String pullId) {
        if (workspaceId == null || workspaceId.isEmpty() || pullId == null || pullId.isEmpty()) return;
        Set<Waiter> waiters = WAITERS.remove(key(workspaceId, pullId));
        if (waiters == null) return;
        for (Waiter waiter : waiters) waiter.signal();
    }

    private static String key(String workspaceId, String pullId) {
        return workspaceId + '\u0000' + pullId;
    }

    static final class Waiter implements AutoCloseable {
        private final String key;
        private final Semaphore ready = new Semaphore(0);
        private final AtomicBoolean closed = new AtomicBoolean();

        private Waiter(String key) { this.key = key; }

        boolean await(long timeoutMs) throws InterruptedException {
            return ready.tryAcquire(Math.max(0, timeoutMs), TimeUnit.MILLISECONDS);
        }

        private void signal() { ready.release(); }

        @Override public void close() {
            if (!closed.compareAndSet(false, true)) return;
            Set<Waiter> waiters = WAITERS.get(key);
            if (waiters != null) {
                waiters.remove(this);
                if (waiters.isEmpty()) WAITERS.remove(key, waiters);
            }
        }
    }
}
