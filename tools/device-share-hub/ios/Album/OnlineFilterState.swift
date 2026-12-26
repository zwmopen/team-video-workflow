import Foundation

/// 通用多维筛选与分一级目录独立记忆引擎（iOS 版，1:1 对齐 Android OnlineFilterState.java）。
/// 零业务硬编码：所有动态业务维度均来自电脑端可选 `_gallery_filter_rules.json` 下发的 `facetDefs`。
public struct OnlineFacetOption: Codable, Hashable {
    public let name: String
    public let count: Int
}

public struct OnlineFacetDefinition: Codable, Hashable {
    public let key: String
    public let label: String
    public let multi: Bool
    public let options: [OnlineFacetOption]

    public init(key: String, label: String, multi: Bool = true, options: [OnlineFacetOption] = []) {
        self.key = key
        self.label = label
        self.multi = multi
        self.options = options
    }

    private enum CodingKeys: String, CodingKey {
        case key, label, multi, options
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let k = try c.decode(String.self, forKey: .key)
        self.key = k
        self.label = (try c.decodeIfPresent(String.self, forKey: .label)).flatMap { $0.isEmpty ? nil : $0 } ?? k
        self.multi = try c.decodeIfPresent(Bool.self, forKey: .multi) ?? true
        self.options = try c.decodeIfPresent([OnlineFacetOption].self, forKey: .options) ?? []
    }
}

public struct OnlineFilterOptionsResult: Codable {
    public let facetDefs: [OnlineFacetDefinition]
    public let months: [OnlineFacetOption]
    public let tags: [OnlineFacetOption]
    public let total: Int

    public init(facetDefs: [OnlineFacetDefinition] = [], months: [OnlineFacetOption] = [],
                tags: [OnlineFacetOption] = [], total: Int = 0) {
        self.facetDefs = facetDefs
        self.months = months
        self.tags = tags
        self.total = total
    }

    private enum CodingKeys: String, CodingKey {
        case facetDefs, months, tags, total
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.facetDefs = try c.decodeIfPresent([OnlineFacetDefinition].self, forKey: .facetDefs) ?? []
        self.months = try c.decodeIfPresent([OnlineFacetOption].self, forKey: .months) ?? []
        self.tags = try c.decodeIfPresent([OnlineFacetOption].self, forKey: .tags) ?? []
        self.total = try c.decodeIfPresent(Int.self, forKey: .total) ?? 0
    }
}

public struct OnlineFilterChipItem: Hashable {
    public let dim: String
    public let value: String
    public let label: String
}

public struct OnlineCategoryFilterState: Codable, Equatable {
    public var subCategories: Set<String> = []
    public var thirdCategories: Set<String> = []
    public var months: Set<String> = []
    public var publishStates: Set<String> = []
    public var seasons: Set<String> = []
    public var flowTypes: Set<String> = []
    public var dynamicFacets: [String: Set<String>] = [:]
    public var sortMode: String = "time_desc"
    public var autoMemory: Bool = true

    public static let unlabeled = "未标注"
    public static let pubUnpublished = "未发布"
    public static let pubPublished = "已发过"
    public static let dimSub = "sub"
    public static let dimThird = "third"
    public static let dimMonth = "month"
    public static let dimPub = "pub"
    public static let dimSeason = "season"
    public static let dimFlow = "flow"
    public static let dimFacetPrefix = "facet:"

    public static let allMonths: [String] = [
        "01月", "02月", "03月", "04月", "05月", "06月",
        "07月", "08月", "09月", "10月", "11月", "12月"
    ]

    public init() {}

    public mutating func clearFilters() {
        subCategories.removeAll()
        thirdCategories.removeAll()
        months.removeAll()
        publishStates.removeAll()
        seasons.removeAll()
        flowTypes.removeAll()
        dynamicFacets.removeAll()
    }

    public func selectedSet(for dim: String) -> Set<String> {
        switch dim {
        case Self.dimSub: return subCategories
        case Self.dimThird: return thirdCategories
        case Self.dimMonth: return months
        case Self.dimPub: return publishStates
        case Self.dimSeason: return seasons
        case Self.dimFlow: return flowTypes
        default:
            if dim.hasPrefix(Self.dimFacetPrefix) {
                let key = String(dim.dropFirst(Self.dimFacetPrefix.count))
                return dynamicFacets[key] ?? []
            }
            return []
        }
    }

    public mutating func toggle(dim: String, value: String) {
        switch dim {
        case Self.dimSub:
            if subCategories.contains(value) { subCategories.remove(value) } else { subCategories.insert(value) }
        case Self.dimThird:
            if thirdCategories.contains(value) { thirdCategories.remove(value) } else { thirdCategories.insert(value) }
        case Self.dimMonth:
            if months.contains(value) { months.remove(value) } else { months.insert(value) }
        case Self.dimPub:
            if publishStates.contains(value) { publishStates.remove(value) } else { publishStates.insert(value) }
        case Self.dimSeason:
            if seasons.contains(value) { seasons.remove(value) } else { seasons.insert(value) }
        case Self.dimFlow:
            if flowTypes.contains(value) { flowTypes.remove(value) } else { flowTypes.insert(value) }
        default:
            if dim.hasPrefix(Self.dimFacetPrefix) {
                let key = String(dim.dropFirst(Self.dimFacetPrefix.count))
                var set = dynamicFacets[key] ?? []
                if set.contains(value) { set.remove(value) } else { set.insert(value) }
                if set.isEmpty { dynamicFacets.removeValue(forKey: key) } else { dynamicFacets[key] = set }
            }
        }
    }

    public mutating func clear(dim: String) {
        switch dim {
        case Self.dimSub: subCategories.removeAll()
        case Self.dimThird: thirdCategories.removeAll()
        case Self.dimMonth: months.removeAll()
        case Self.dimPub: publishStates.removeAll()
        case Self.dimSeason: seasons.removeAll()
        case Self.dimFlow: flowTypes.removeAll()
        default:
            if dim.hasPrefix(Self.dimFacetPrefix) {
                let key = String(dim.dropFirst(Self.dimFacetPrefix.count))
                dynamicFacets.removeValue(forKey: key)
            }
        }
    }

    public var activeCount: Int {
        let dyn = dynamicFacets.values.reduce(0) { $0 + $1.count }
        return subCategories.count + thirdCategories.count + months.count
            + publishStates.count + seasons.count + flowTypes.count + dyn
    }

    public mutating func applyQuickPreset(_ presetId: String, currentMonth: Int) {
        let m = max(1, min(12, currentMonth))
        switch presetId {
        case "clear":
            clearFilters()
        case "this_month":
            months = [String(format: "%02d月", m)]
        case "recent_two_months":
            let prev = m == 1 ? 12 : m - 1
            months = [String(format: "%02d月", prev), String(format: "%02d月", m)]
        case "unpub":
            publishStates = [Self.pubUnpublished]
        default:
            break
        }
    }

    public func matches(work: OnlineWorkEntry, excluding excludeDim: String? = nil) -> Bool {
        if excludeDim != Self.dimSub && !subCategories.isEmpty {
            let v = OnlineFilterHelper.nonEmptyOrUnlabeled(work.subCategory)
            if !subCategories.contains(v) { return false }
        }
        if excludeDim != Self.dimThird && !thirdCategories.isEmpty {
            let v = OnlineFilterHelper.nonEmptyOrUnlabeled(work.thirdCategory)
            if !thirdCategories.contains(v) { return false }
        }
        if excludeDim != Self.dimMonth && !months.isEmpty {
            let v = OnlineFilterHelper.nonEmptyOrUnlabeled(OnlineFilterHelper.resolveMonth(work))
            if !months.contains(v) { return false }
        }
        if excludeDim != Self.dimPub && !publishStates.isEmpty {
            let v = work.useCount > 0 ? Self.pubPublished : Self.pubUnpublished
            if !publishStates.contains(v) { return false }
        }
        if excludeDim != Self.dimSeason && !seasons.isEmpty {
            let v = OnlineFilterHelper.nonEmptyOrUnlabeled(work.season)
            if !seasons.contains(v) { return false }
        }
        if excludeDim != Self.dimFlow && !flowTypes.isEmpty {
            let v = OnlineFilterHelper.nonEmptyOrUnlabeled(work.flowType)
            if !flowTypes.contains(v) { return false }
        }
        for (key, wanted) in dynamicFacets where !wanted.isEmpty {
            if excludeDim == (Self.dimFacetPrefix + key) { continue }
            let vals = work.facets[key] ?? []
            if vals.isEmpty {
                if !wanted.contains(Self.unlabeled) { return false }
            } else if !vals.contains(where: { wanted.contains($0) }) {
                return false
            }
        }
        return true
    }

    public func activeChips(facetLabels: [String: String] = [:]) -> [OnlineFilterChipItem] {
        var out: [OnlineFilterChipItem] = []
        for v in subCategories.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimSub, value: v, label: v)) }
        for v in thirdCategories.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimThird, value: v, label: v)) }
        for v in months.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimMonth, value: v, label: v)) }
        for key in dynamicFacets.keys.sorted() {
            let dim = Self.dimFacetPrefix + key
            for v in (dynamicFacets[key] ?? []).sorted() {
                let prefix = (v == Self.unlabeled && facetLabels[key] != nil) ? "\(facetLabels[key]!):" : ""
                out.append(OnlineFilterChipItem(dim: dim, value: v, label: prefix + v))
            }
        }
        for v in seasons.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimSeason, value: v, label: v)) }
        for v in flowTypes.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimFlow, value: v, label: v)) }
        for v in publishStates.sorted() { out.append(OnlineFilterChipItem(dim: Self.dimPub, value: v, label: v)) }
        return out
    }
}

public enum OnlineFilterHelper {
    public static func nonEmptyOrUnlabeled(_ raw: String) -> String {
        let s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return s.isEmpty ? OnlineCategoryFilterState.unlabeled : s
    }

    public static func resolveMonth(_ work: OnlineWorkEntry) -> String {
        let m = work.month.trimmingCharacters(in: .whitespacesAndNewlines)
        if !m.isEmpty { return m }
        let fd = work.formattedDate
        if fd.count >= 7 {
            let idx4 = fd.index(fd.startIndex, offsetBy: 4)
            if fd[idx4] == "-" {
                let start = fd.index(fd.startIndex, offsetBy: 5)
                let end = fd.index(fd.startIndex, offsetBy: 7)
                let mm = String(fd[start..<end])
                if let num = Int(mm), num >= 1 && num <= 12 {
                    return String(format: "%02d月", num)
                }
            }
        }
        return ""
    }

    public static func countFacet(works: [OnlineWorkEntry], draft: OnlineCategoryFilterState,
                                  dim: String, value: String) -> Int {
        var count = 0
        for w in works {
            if !draft.matches(work: w, excluding: dim) { continue }
            switch dim {
            case OnlineCategoryFilterState.dimSub:
                if nonEmptyOrUnlabeled(w.subCategory) == value { count += 1 }
            case OnlineCategoryFilterState.dimThird:
                if nonEmptyOrUnlabeled(w.thirdCategory) == value { count += 1 }
            case OnlineCategoryFilterState.dimMonth:
                if nonEmptyOrUnlabeled(resolveMonth(w)) == value { count += 1 }
            case OnlineCategoryFilterState.dimPub:
                let v = w.useCount > 0 ? OnlineCategoryFilterState.pubPublished : OnlineCategoryFilterState.pubUnpublished
                if v == value { count += 1 }
            case OnlineCategoryFilterState.dimSeason:
                if nonEmptyOrUnlabeled(w.season) == value { count += 1 }
            case OnlineCategoryFilterState.dimFlow:
                if nonEmptyOrUnlabeled(w.flowType) == value { count += 1 }
            default:
                if dim.hasPrefix(OnlineCategoryFilterState.dimFacetPrefix) {
                    let key = String(dim.dropFirst(OnlineCategoryFilterState.dimFacetPrefix.count))
                    let vals = w.facets[key] ?? []
                    if vals.isEmpty {
                        if value == OnlineCategoryFilterState.unlabeled { count += 1 }
                    } else if vals.contains(value) {
                        count += 1
                    }
                }
            }
        }
        return count
    }

    public static func distinctOptions(works: [OnlineWorkEntry], dim: String) -> [String] {
        var counts: [String: Int] = [:]
        var hasReal = false
        for w in works {
            if dim == OnlineCategoryFilterState.dimSub {
                let raw = w.subCategory.trimmingCharacters(in: .whitespacesAndNewlines)
                if !raw.isEmpty { hasReal = true }
                counts[raw.isEmpty ? OnlineCategoryFilterState.unlabeled : raw, default: 0] += 1
            } else if dim == OnlineCategoryFilterState.dimThird {
                let raw = w.thirdCategory.trimmingCharacters(in: .whitespacesAndNewlines)
                if !raw.isEmpty { hasReal = true }
                counts[raw.isEmpty ? OnlineCategoryFilterState.unlabeled : raw, default: 0] += 1
            } else if dim.hasPrefix(OnlineCategoryFilterState.dimFacetPrefix) {
                let key = String(dim.dropFirst(OnlineCategoryFilterState.dimFacetPrefix.count))
                let vals = w.facets[key] ?? []
                if vals.isEmpty {
                    counts[OnlineCategoryFilterState.unlabeled, default: 0] += 1
                } else {
                    hasReal = true
                    for val in vals where !val.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                        counts[val, default: 0] += 1
                    }
                }
            }
        }
        if (dim == OnlineCategoryFilterState.dimSub || dim == OnlineCategoryFilterState.dimThird) && !hasReal {
            return []
        }
        return counts.keys.sorted { a, b in
            if a == OnlineCategoryFilterState.unlabeled { return false }
            if b == OnlineCategoryFilterState.unlabeled { return true }
            let ca = counts[a] ?? 0
            let cb = counts[b] ?? 0
            return ca != cb ? ca > cb : a < b
        }
    }
}

public final class OnlineFilterMemoryStore {
    public static let defaultsKey = "online_multidim_filter_memory_v2"
    private var slots: [String: OnlineCategoryFilterState] = [:]

    public init() {}

    private static func normalize(_ key: String) -> String {
        let s = key.trimmingCharacters(in: .whitespacesAndNewlines)
        return s.isEmpty ? "全部" : s
    }

    public func state(for categoryKey: String) -> OnlineCategoryFilterState {
        return slots[Self.normalize(categoryKey)] ?? OnlineCategoryFilterState()
    }

    public func setState(_ state: OnlineCategoryFilterState, for categoryKey: String) {
        slots[Self.normalize(categoryKey)] = state
    }

    public func clearAll() {
        slots.removeAll()
    }

    public func encodeData() -> Data? {
        return try? JSONEncoder().encode(slots)
    }

    public static func decode(from data: Data?) -> OnlineFilterMemoryStore {
        let store = OnlineFilterMemoryStore()
        guard let data = data,
              let decoded = try? JSONDecoder().decode([String: OnlineCategoryFilterState].self, from: data) else {
            return store
        }
        store.slots = decoded
        return store
    }

    public func saveToDefaults() {
        if let data = encodeData() {
            UserDefaults.standard.set(data, forKey: Self.defaultsKey)
        }
    }

    public static func loadFromDefaults() -> OnlineFilterMemoryStore {
        return decode(from: UserDefaults.standard.data(forKey: defaultsKey))
    }
}
