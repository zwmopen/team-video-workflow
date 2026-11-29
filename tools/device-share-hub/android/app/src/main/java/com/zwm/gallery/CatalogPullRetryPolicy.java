package com.zwm.gallery;

/** Bounded HTTP readiness retry policy for on-demand catalog originals. */
final class CatalogPullRetryPolicy {
    static final long DEADLINE_MS = 45_000L;
    private static final long INITIAL_RETRY_MS = 650L;
    private static final long MAX_RETRY_MS = 2_000L;

    private CatalogPullRetryPolicy() {}

    static long retryDelayMillis(int retryIndex) {
        if (retryIndex <= 0) return INITIAL_RETRY_MS;
        if (retryIndex == 1) return INITIAL_RETRY_MS * 2;
        return MAX_RETRY_MS;
    }

    static boolean isNotReady(int statusCode, String errorCode) {
        return statusCode == 404 && "pull_not_ready".equals(errorCode);
    }
}
