package com.zwm.gallery;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class OnlineFilterStateTest {

    private static OnlineWorkEntry makeWork(String id, String l1, String sub, String third,
                                            String month, int useCount, Map<String, List<String>> facets) {
        OnlineWorkEntry e = new OnlineWorkEntry(
                id, id, l1, "待首发", useCount, 10, useCount > 0, Math.max(0, 10 - useCount),
                "", Collections.singletonList("P1.png"), 1, "文案", true, Collections.emptyList(),
                1700000000000L
        );
        e.categoryRaw = l1;
        e.subCategory = sub;
        e.thirdCategory = third;
        e.month = month;
        e.facets = facets == null ? Collections.emptyMap() : facets;
        return e;
    }

    private static Map<String, List<String>> facet(String k, String... vals) {
        Map<String, List<String>> m = new HashMap<>();
        m.put(k, Arrays.asList(vals));
        return m;
    }

    @Test
    public void crossFacetCountingAndUnlabeled() {
        List<OnlineWorkEntry> works = Arrays.asList(
                makeWork("w1", "精准团建", "12月", "", "12月", 0, facet("city", "安吉")),
                makeWork("w2", "精准团建", "12月", "苏州", "12月", 1, facet("city", "苏州")),
                makeWork("w3", "精准团建", "01月", "", "01月", 0, Collections.emptyMap())
        );
        OnlineFilterState.CategoryFilterState st = new OnlineFilterState.CategoryFilterState();
        st.months.add("12月");
        // Exclude city when counting city facet under month=12月
        assertEquals(1, OnlineFilterState.countFacet(works, st, "facet:city", "安吉"));
        assertEquals(1, OnlineFilterState.countFacet(works, st, "facet:city", "苏州"));
        assertEquals(0, OnlineFilterState.countFacet(works, st, "facet:city", OnlineFilterState.UNLABELED));
        // Excluding month still shows 01月 count=1
        assertEquals(1, OnlineFilterState.countFacet(works, st, OnlineFilterState.DIM_MONTH, "01月"));

        st.months.clear();
        st.dynamicFacets.put("city", new java.util.LinkedHashSet<>(Collections.singletonList(OnlineFilterState.UNLABELED)));
        assertFalse(st.matches(works.get(0)));
        assertTrue(st.matches(works.get(2)));
    }

    @Test
    public void independentMemoryPerL1AndJsonRoundTrip() {
        OnlineFilterState.MemoryStore store = new OnlineFilterState.MemoryStore();
        OnlineFilterState.CategoryFilterState s1 = store.getOrCreate("精准团建");
        s1.months.add("12月");
        s1.sortMode = "time_desc";
        s1.dynamicFacets.put("city", new java.util.LinkedHashSet<>(Collections.singletonList("安吉")));

        OnlineFilterState.CategoryFilterState s2 = store.getOrCreate("民宿别墅");
        s2.publishStates.add(OnlineFilterState.PUB_UNPUBLISHED);
        s2.sortMode = "size_desc";

        String json = store.toJson();
        OnlineFilterState.MemoryStore restored = OnlineFilterState.MemoryStore.fromJson(json);

        OnlineFilterState.CategoryFilterState r1 = restored.getOrCreate("精准团建");
        assertTrue(r1.months.contains("12月"));
        assertEquals("time_desc", r1.sortMode);
        assertEquals(2, r1.activeCount());

        OnlineFilterState.CategoryFilterState r2 = restored.getOrCreate("民宿别墅");
        assertFalse(r2.months.contains("12月"));
        assertTrue(r2.publishStates.contains(OnlineFilterState.PUB_UNPUBLISHED));
        assertEquals("size_desc", r2.sortMode);
    }

    @Test
    public void quickPresetsAndSubcategoryVisibility() {
        OnlineFilterState.CategoryFilterState st = new OnlineFilterState.CategoryFilterState();
        st.applyQuickPreset("recent_two_months", 1);
        assertTrue(st.months.contains("12月"));
        assertTrue(st.months.contains("01月"));

        List<OnlineWorkEntry> flat = Collections.singletonList(
                makeWork("w1", "民宿别墅", "", "", "12月", 0, Collections.emptyMap())
        );
        assertTrue(OnlineFilterState.distinctOptions(flat, OnlineFilterState.DIM_SUB).isEmpty());
    }

    @Test
    public void sortModeDefaultsToTimeDescAndNormalizesLegacyDefault() {
        OnlineFilterState.CategoryFilterState fresh = new OnlineFilterState.CategoryFilterState();
        assertEquals("time_desc", fresh.sortMode);

        String legacy = "{\"精准团建\":{\"sortMode\":\"default\",\"autoMemory\":true}}";
        OnlineFilterState.MemoryStore restored = OnlineFilterState.MemoryStore.fromJson(legacy);
        assertEquals("time_desc", restored.getOrCreate("精准团建").sortMode);
    }
}
