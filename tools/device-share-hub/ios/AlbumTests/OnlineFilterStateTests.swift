import XCTest
@testable import Album

final class OnlineFilterStateTests: XCTestCase {
    private func makeWork(id: String, l1: String, sub: String = "", third: String = "",
                          month: String = "", useCount: Int = 0,
                          facets: [String: [String]] = [:]) -> OnlineWorkEntry {
        return OnlineWorkEntry(
            id: id, title: id, destination: l1, stage: "待首发",
            useCount: useCount, maxUses: 10, used: useCount > 0,
            remainingUses: max(0, 10 - useCount), statusLabel: "",
            images: ["P1.png"], imageCount: 1, copyText: "文案",
            hasCopyText: true, dispatchedTo: [], updatedAt: 1700000000000,
            categoryRaw: l1, subCategory: sub, thirdCategory: third,
            month: month, facets: facets
        )
    }

    func testCrossFacetCountingAndUnlabeled() {
        let works = [
            makeWork(id: "w1", l1: "精准团建", sub: "12月", month: "12月", facets: ["city": ["安吉"]]),
            makeWork(id: "w2", l1: "精准团建", sub: "12月", third: "苏州", month: "12月", useCount: 1, facets: ["city": ["苏州"]]),
            makeWork(id: "w3", l1: "精准团建", sub: "01月", month: "01月")
        ]
        var st = OnlineCategoryFilterState()
        st.months = ["12月"]
        XCTAssertEqual(OnlineFilterHelper.countFacet(works: works, draft: st, dim: "facet:city", value: "安吉"), 1)
        XCTAssertEqual(OnlineFilterHelper.countFacet(works: works, draft: st, dim: "facet:city", value: "苏州"), 1)
        XCTAssertEqual(OnlineFilterHelper.countFacet(works: works, draft: st, dim: "facet:city", value: OnlineCategoryFilterState.unlabeled), 0)
        XCTAssertEqual(OnlineFilterHelper.countFacet(works: works, draft: st, dim: OnlineCategoryFilterState.dimMonth, value: "01月"), 1)

        st.months.removeAll()
        st.dynamicFacets["city"] = [OnlineCategoryFilterState.unlabeled]
        XCTAssertFalse(st.matches(work: works[0]))
        XCTAssertTrue(st.matches(work: works[2]))
    }

    func testIndependentMemoryPerL1RoundTrip() {
        let store = OnlineFilterMemoryStore()
        var s1 = OnlineCategoryFilterState()
        s1.months = ["12月"]
        s1.sortMode = "time_desc"
        s1.dynamicFacets["city"] = ["安吉"]
        store.setState(s1, for: "精准团建")

        var s2 = OnlineCategoryFilterState()
        s2.publishStates = [OnlineCategoryFilterState.pubUnpublished]
        s2.sortMode = "size_desc"
        store.setState(s2, for: "民宿别墅")

        let restored = OnlineFilterMemoryStore.decode(from: store.encodeData())
        XCTAssertEqual(restored.state(for: "精准团建").months, ["12月"])
        XCTAssertEqual(restored.state(for: "精准团建").activeCount, 2)
        XCTAssertEqual(restored.state(for: "民宿别墅").publishStates, [OnlineCategoryFilterState.pubUnpublished])
        XCTAssertTrue(restored.state(for: "民宿别墅").months.isEmpty)
        XCTAssertEqual(restored.state(for: "民宿别墅").sortMode, "size_desc")
    }

    func testQuickPresetRecentTwoMonthsWrapAround() {
        var st = OnlineCategoryFilterState()
        st.applyQuickPreset("recent_two_months", currentMonth: 1)
        XCTAssertEqual(st.months, ["12月", "01月"])
    }
}
