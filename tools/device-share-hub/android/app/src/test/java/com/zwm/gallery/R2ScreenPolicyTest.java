package com.zwm.gallery;

import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

public class R2ScreenPolicyTest {
    private static final String PERIOD = "2026-11";
    private static final long NOW = 1795000000000L;
    private JSONObject billing, ratios, evaluation, policy, envelope;

    @org.junit.Before public void setUp() throws org.json.JSONException {
        billing = new JSONObject().put("period", PERIOD).put("verified", true)
            .put("updatedAt", NOW).put("storageGbMonth", 0).put("classAOps", 0).put("classBOps", 0);
        ratios = new JSONObject().put("storageRatio", 0.25)
            .put("classARatio", 0.5).put("classBRatio", 0.75);
        evaluation = new JSONObject().put("valid", true).put("ratios", ratios)
            .put("estimatedCostUsd", 1.25);
        policy = new JSONObject().put("enabled", true).put("accountBilling", billing);
        envelope = new JSONObject().put("policy", policy).put("evaluation", evaluation);
    }

    private R2ScreenPolicy snapshot() { return new R2ScreenPolicy(envelope, PERIOD, NOW); }

    private static void metrics(R2ScreenPolicy s, double storage, double a, double b, double cost) {
        assertEquals(storage, s.storageRatio, 0);
        assertEquals(a, s.classARatio, 0);
        assertEquals(b, s.classBRatio, 0);
        assertEquals(cost, s.cost, 0);
    }

    @Test public void readsNestedPolicyAndEvaluation() throws org.json.JSONException {
        envelope.put("locked", true).put("enabled", false);
        R2ScreenPolicy s = snapshot();
        assertTrue(s.enabled);
        assertFalse(s.locked);
        assertTrue(s.valid);
        metrics(s, 0.25, 0.5, 0.75, 1.25);
        policy.put("locked", true);
        s = snapshot();
        assertTrue(s.locked);
        assertFalse(s.enabled);
    }

    @Test public void missingValuesAreUnknownButReportedZeroIsZero() throws org.json.JSONException {
        ratios.remove("storageRatio");
        ratios.put("classARatio", 0);
        evaluation.put("estimatedCostUsd", 0);
        R2ScreenPolicy s = snapshot();
        assertTrue(s.valid);
        metrics(s, -1, 0, 0.75, 0);
    }

    @Test public void expiresJustAfterSixHours() throws org.json.JSONException {
        long cutoff = NOW - 6 * 3600000L;
        billing.put("updatedAt", cutoff);
        assertTrue(snapshot().valid);
        billing.put("updatedAt", cutoff - 1);
        assertUnknown();
    }

    private void assertUnknown() {
        R2ScreenPolicy s = snapshot();
        assertFalse(s.valid);
        metrics(s, -1, -1, -1, -1);
    }

    @Test public void incompleteBillingCannotValidateEvaluation() throws org.json.JSONException {
        billing.remove("classBOps");
        assertUnknown();
    }

    @Test public void wrongPeriodCannotValidateEvaluation() throws org.json.JSONException {
        billing.put("period", "2026-10");
        assertUnknown();
    }

    @Test public void unverifiedBillingCannotValidateEvaluation() throws org.json.JSONException {
        billing.put("verified", false);
        assertUnknown();
    }

    @Test public void invalidEvaluationHidesItsNumbers() throws org.json.JSONException {
        evaluation.put("valid", false);
        assertUnknown();
    }
}
