package com.zwm.gallery;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class CatalogPullRetryPolicyTest {
    @Test public void retryDelayDoublesThenCapsAtTwoSeconds() {
        assertEquals(650L, CatalogPullRetryPolicy.retryDelayMillis(0));
        assertEquals(1_300L, CatalogPullRetryPolicy.retryDelayMillis(1));
        assertEquals(2_000L, CatalogPullRetryPolicy.retryDelayMillis(2));
        assertEquals(2_000L, CatalogPullRetryPolicy.retryDelayMillis(100));
        assertEquals(650L, CatalogPullRetryPolicy.retryDelayMillis(-1));
    }

    @Test public void onlyExplicitTemporaryNotReady404IsRetried() {
        assertTrue(CatalogPullRetryPolicy.isNotReady(404, "pull_not_ready"));
        assertFalse(CatalogPullRetryPolicy.isNotReady(404, "pull_missing"));
        assertFalse(CatalogPullRetryPolicy.isNotReady(409, "pull_unavailable"));
        assertFalse(CatalogPullRetryPolicy.isNotReady(403, "pull_not_ready"));
        assertFalse(CatalogPullRetryPolicy.isNotReady(404, ""));
    }
}
