package com.zwm.gallery;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class CatalogPullReadySignalTest {
    @Test public void notificationWakesOnlyMatchingWorkspaceAndPull() throws Exception {
        try (CatalogPullReadySignal.Waiter match = CatalogPullReadySignal.register("ws-a", "pull-1");
             CatalogPullReadySignal.Waiter otherWorkspace = CatalogPullReadySignal.register("ws-b", "pull-1");
             CatalogPullReadySignal.Waiter otherPull = CatalogPullReadySignal.register("ws-a", "pull-2")) {
            CatalogPullReadySignal.notifyReady("ws-a", "pull-1");
            assertTrue(match.await(0));
            assertFalse(match.await(0));
            assertFalse(otherWorkspace.await(0));
            assertFalse(otherPull.await(0));
        }
    }

    @Test public void unmatchedEventDoesNotWakeWaiter() throws Exception {
        try (CatalogPullReadySignal.Waiter waiter = CatalogPullReadySignal.register("ws-a", "pull-1")) {
            CatalogPullReadySignal.notifyReady("ws-a", "unknown-pull");
            assertFalse(waiter.await(0));
        }
    }
}
