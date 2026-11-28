package com.zwm.gallery;

import org.json.JSONObject;
import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;

public final class TransferUsageDialogTest {
    @Test public void supportsDirectAndWrappedCloudPayloads() throws Exception {
        JSONObject stats = new JSONObject().put("month", new JSONObject());
        assertSame(stats, TransferUsageDialog.cloudPayload(stats));
        assertSame(stats, TransferUsageDialog.cloudPayload(new JSONObject().put("stats", stats)));
        assertNull(TransferUsageDialog.cloudPayload(new JSONObject().put("ok", true)));
    }

    @Test public void missingAndInvalidCountsAreDifferentFromZero() throws Exception {
        JSONObject fields = new JSONObject()
                .put("zero", 0)
                .put("long", Long.MAX_VALUE)
                .put("text", "0")
                .put("flag", false)
                .put("negative", -1)
                .put("fraction", 1.5);
        assertEquals(0L, TransferUsageDialog.count(fields, "zero").longValue());
        assertEquals(Long.MAX_VALUE, TransferUsageDialog.count(fields, "long").longValue());
        for (String key : new String[] {"text", "flag", "negative", "fraction", "absent"}) {
            assertNull(key, TransferUsageDialog.count(fields, key));
        }
    }
}
