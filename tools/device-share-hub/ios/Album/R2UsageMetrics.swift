import Foundation
import CoreFoundation

struct R2UsageMetrics {
    let uploadBytes, downloadBytes, activeBytes: Double?
    let storageRatio, classARatio, classBRatio, costUSD: Double?

    init(stats: [String: Any], month: String) {
        func number(_ value: Any?) -> Double? {
            guard let n = value as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(),
                  n.doubleValue.isFinite, n.doubleValue >= 0 else { return nil }
            return n.doubleValue
        }
        let r2 = stats["r2"] as? [String: Any]
        activeBytes = number(r2?["activeBytes"])
        let monthly = stats["monthKey"] as? String == month ? stats["month"] as? [String: Any] : nil
        uploadBytes = number(monthly?["r2UploadBytes"])
        downloadBytes = number(monthly?["r2DownloadBytes"])

        // The guard's quota ratios include in-flight reservations, not just billed usage.
        let protection = stats["r2Protection"] as? [String: Any]
        let billing = protection?["accountBillingUsage"] as? [String: Any]
        let verified = billing?["verified"] as? NSNumber
        let matches = verified.map { CFGetTypeID($0) == CFBooleanGetTypeID() && $0.boolValue } == true && billing?["period"] as? String == month
        let s = matches ? number(billing?["storageGbMonth"]) : nil
        let a = matches ? number(billing?["classAOps"]) : nil
        let b = matches ? number(billing?["classBOps"]) : nil
        storageRatio = s.map { $0 / 10 }
        classARatio = a.map { $0 / 1_000_000 }
        classBRatio = b.map { $0 / 10_000_000 }
        if let s = s, let a = a, let b = b {
            costUSD = ceil(max(0, s - 10)) * 0.015
                + ceil(max(0, a - 1_000_000) / 1_000_000) * 4.50
                + ceil(max(0, b - 10_000_000) / 1_000_000) * 0.36
        } else { costUSD = nil }
    }
}
