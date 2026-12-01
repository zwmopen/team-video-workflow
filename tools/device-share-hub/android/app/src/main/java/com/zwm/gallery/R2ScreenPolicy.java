package com.zwm.gallery;

import org.json.JSONObject;

/** Presentation snapshot of /v1/r2/policy; workspace traffic is not account billing. */
final class R2ScreenPolicy {
    final boolean locked, enabled, valid;
    final double storageRatio, classARatio, classBRatio, cost;
    final JSONObject billing;

    R2ScreenPolicy(JSONObject envelope, String period, long now) {
        JSONObject policy = envelope == null ? null : envelope.optJSONObject("policy");
        locked = policy != null && policy.optBoolean("locked", false);
        enabled = !locked && policy != null && policy.optBoolean("enabled", false);
        billing = policy == null ? null : policy.optJSONObject("accountBilling");
        JSONObject evaluation = envelope == null ? null : envelope.optJSONObject("evaluation");
        long updated = billing == null ? -1 : billing.optLong("updatedAt", -1);
        valid = billing != null && billing.optBoolean("verified", false)
                && period.equals(billing.optString("period")) && updated > 0 && updated <= now
                && now - updated <= 6 * 60 * 60 * 1000L && "Standard".equals(billing.optString("storageClass", "Standard"))
                && number(billing, "storageGbMonth") >= 0 && number(billing, "classAOps") >= 0 && number(billing, "classBOps") >= 0
                && evaluation != null && evaluation.optBoolean("valid", false);
        JSONObject ratios = valid ? evaluation.optJSONObject("ratios") : null;
        storageRatio = number(ratios, "storageRatio");
        classARatio = number(ratios, "classARatio");
        classBRatio = number(ratios, "classBRatio");
        cost = number(valid ? evaluation : null, "estimatedCostUsd");
    }

    private static double number(JSONObject obj, String key) {
        double n = obj == null ? -1 : obj.optDouble(key, -1);
        return Double.isFinite(n) && n >= 0 ? n : -1;
    }
}
