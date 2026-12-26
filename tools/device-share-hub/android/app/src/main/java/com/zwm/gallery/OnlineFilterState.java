package com.zwm.gallery;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/**
 * Generic multi-dimensional filter state and per-L1 independent memory store.
 * Zero business-specific names are hardcoded here: dynamic dimensions come from
 * the PC server's optional _gallery_filter_rules.json via /api/online/filter-options.
 */
public final class OnlineFilterState {
    public static final String UNLABELED = "未标注";
    public static final String PUB_UNPUBLISHED = "未发布";
    public static final String PUB_PUBLISHED = "已发过";
    public static final String DIM_SUB = "sub";
    public static final String DIM_THIRD = "third";
    public static final String DIM_MONTH = "month";
    public static final String DIM_PUB = "pub";
    public static final String DIM_SEASON = "season";
    public static final String DIM_FLOW = "flow";
    public static final String DIM_FACET_PREFIX = "facet:";
    public static final String PREF_MEMORY_KEY = "online_multidim_filter_memory_v2";

    public static final List<String> ALL_MONTHS = Collections.unmodifiableList(Arrays.asList(
            "01月", "02月", "03月", "04月", "05月", "06月",
            "07月", "08月", "09月", "10月", "11月", "12月"
    ));

    private OnlineFilterState() {}

    public static final class CategoryFilterState {
        public final Set<String> subCategories = new LinkedHashSet<>();
        public final Set<String> thirdCategories = new LinkedHashSet<>();
        public final Set<String> months = new LinkedHashSet<>();
        public final Set<String> publishStates = new LinkedHashSet<>();
        public final Set<String> seasons = new LinkedHashSet<>();
        public final Set<String> flowTypes = new LinkedHashSet<>();
        public final Map<String, Set<String>> dynamicFacets = new LinkedHashMap<>();
        public String sortMode = "time_desc";
        public boolean autoMemory = true;

        public CategoryFilterState copy() {
            CategoryFilterState out = new CategoryFilterState();
            out.subCategories.addAll(this.subCategories);
            out.thirdCategories.addAll(this.thirdCategories);
            out.months.addAll(this.months);
            out.publishStates.addAll(this.publishStates);
            out.seasons.addAll(this.seasons);
            out.flowTypes.addAll(this.flowTypes);
            for (Map.Entry<String, Set<String>> e : this.dynamicFacets.entrySet()) {
                out.dynamicFacets.put(e.getKey(), new LinkedHashSet<>(e.getValue()));
            }
            out.sortMode = this.sortMode;
            out.autoMemory = this.autoMemory;
            return out;
        }

        public void clearFilters() {
            subCategories.clear();
            thirdCategories.clear();
            months.clear();
            publishStates.clear();
            seasons.clear();
            flowTypes.clear();
            dynamicFacets.clear();
        }

        public Set<String> selectedSetForDim(String dim) {
            if (DIM_SUB.equals(dim)) return subCategories;
            if (DIM_THIRD.equals(dim)) return thirdCategories;
            if (DIM_MONTH.equals(dim)) return months;
            if (DIM_PUB.equals(dim)) return publishStates;
            if (DIM_SEASON.equals(dim)) return seasons;
            if (DIM_FLOW.equals(dim)) return flowTypes;
            if (dim != null && dim.startsWith(DIM_FACET_PREFIX)) {
                String key = dim.substring(DIM_FACET_PREFIX.length());
                Set<String> set = dynamicFacets.get(key);
                if (set == null) {
                    set = new LinkedHashSet<>();
                    dynamicFacets.put(key, set);
                }
                return set;
            }
            return new LinkedHashSet<>();
        }

        public void clearDim(String dim) {
            if (DIM_SUB.equals(dim)) subCategories.clear();
            else if (DIM_THIRD.equals(dim)) thirdCategories.clear();
            else if (DIM_MONTH.equals(dim)) months.clear();
            else if (DIM_PUB.equals(dim)) publishStates.clear();
            else if (DIM_SEASON.equals(dim)) seasons.clear();
            else if (DIM_FLOW.equals(dim)) flowTypes.clear();
            else if (dim != null && dim.startsWith(DIM_FACET_PREFIX)) {
                String key = dim.substring(DIM_FACET_PREFIX.length());
                dynamicFacets.remove(key);
            }
        }

        public int activeCount() {
            int n = subCategories.size() + thirdCategories.size() + months.size()
                    + publishStates.size() + seasons.size() + flowTypes.size();
            for (Set<String> s : dynamicFacets.values()) {
                if (s != null) n += s.size();
            }
            return n;
        }

        public String signature() {
            StringBuilder sb = new StringBuilder();
            sb.append("sub=").append(new TreeSet<>(subCategories))
              .append("|third=").append(new TreeSet<>(thirdCategories))
              .append("|m=").append(new TreeSet<>(months))
              .append("|pub=").append(new TreeSet<>(publishStates))
              .append("|s=").append(new TreeSet<>(seasons))
              .append("|f=").append(new TreeSet<>(flowTypes))
              .append("|sort=").append(sortMode == null ? "time_desc" : sortMode);
            for (String k : new TreeSet<>(dynamicFacets.keySet())) {
                Set<String> s = dynamicFacets.get(k);
                if (s != null && !s.isEmpty()) {
                    sb.append("|fc:").append(k).append("=").append(new TreeSet<>(s));
                }
            }
            return sb.toString();
        }

        public void applyQuickPreset(String presetId, int currentMonthOneBased) {
            if ("clear".equals(presetId)) {
                clearFilters();
                return;
            }
            if ("this_month".equals(presetId)) {
                months.clear();
                months.add(String.format(Locale.ROOT, "%02d月", clampMonth(currentMonthOneBased)));
                return;
            }
            if ("recent_two_months".equals(presetId)) {
                int cur = clampMonth(currentMonthOneBased);
                int prev = cur == 1 ? 12 : cur - 1;
                months.clear();
                months.add(String.format(Locale.ROOT, "%02d月", prev));
                months.add(String.format(Locale.ROOT, "%02d月", cur));
                return;
            }
            if ("unpub".equals(presetId)) {
                publishStates.clear();
                publishStates.add(PUB_UNPUBLISHED);
            }
        }

        private static int clampMonth(int m) {
            if (m < 1) return 1;
            if (m > 12) return 12;
            return m;
        }

        public boolean matches(OnlineWorkEntry work) {
            return matches(work, null);
        }

        public boolean matches(OnlineWorkEntry work, String excludeDim) {
            if (work == null) return false;
            if (!DIM_SUB.equals(excludeDim) && !subCategories.isEmpty()) {
                String v = nonEmptyOrUnlabeled(work.subCategory);
                if (!subCategories.contains(v)) return false;
            }
            if (!DIM_THIRD.equals(excludeDim) && !thirdCategories.isEmpty()) {
                String v = nonEmptyOrUnlabeled(work.thirdCategory);
                if (!thirdCategories.contains(v)) return false;
            }
            if (!DIM_MONTH.equals(excludeDim) && !months.isEmpty()) {
                String v = nonEmptyOrUnlabeled(resolveMonth(work));
                if (!months.contains(v)) return false;
            }
            if (!DIM_PUB.equals(excludeDim) && !publishStates.isEmpty()) {
                String v = work.useCount > 0 ? PUB_PUBLISHED : PUB_UNPUBLISHED;
                if (!publishStates.contains(v)) return false;
            }
            if (!DIM_SEASON.equals(excludeDim) && !seasons.isEmpty()) {
                String v = nonEmptyOrUnlabeled(work.season);
                if (!seasons.contains(v)) return false;
            }
            if (!DIM_FLOW.equals(excludeDim) && !flowTypes.isEmpty()) {
                String v = nonEmptyOrUnlabeled(work.flowType);
                if (!flowTypes.contains(v)) return false;
            }
            for (Map.Entry<String, Set<String>> e : dynamicFacets.entrySet()) {
                String key = e.getKey();
                Set<String> wanted = e.getValue();
                if (wanted == null || wanted.isEmpty()) continue;
                String dimToken = DIM_FACET_PREFIX + key;
                if (dimToken.equals(excludeDim)) continue;
                List<String> vals = work.facets != null ? work.facets.get(key) : null;
                if (vals == null || vals.isEmpty()) {
                    if (!wanted.contains(UNLABELED)) return false;
                } else {
                    boolean hit = false;
                    for (String val : vals) {
                        if (wanted.contains(val)) {
                            hit = true;
                            break;
                        }
                    }
                    if (!hit) return false;
                }
            }
            return true;
        }

        public List<ChipItem> toActiveChips(Map<String, String> facetLabels) {
            List<ChipItem> out = new ArrayList<>();
            for (String v : subCategories) out.add(new ChipItem(DIM_SUB, v, v));
            for (String v : thirdCategories) out.add(new ChipItem(DIM_THIRD, v, v));
            for (String v : months) out.add(new ChipItem(DIM_MONTH, v, v));
            for (Map.Entry<String, Set<String>> e : dynamicFacets.entrySet()) {
                String key = e.getKey();
                String dim = DIM_FACET_PREFIX + key;
                Set<String> vals = e.getValue();
                if (vals == null) continue;
                for (String v : vals) {
                    String prefix = (facetLabels != null && facetLabels.containsKey(key) && UNLABELED.equals(v))
                            ? facetLabels.get(key) + ":" : "";
                    out.add(new ChipItem(dim, v, prefix + v));
                }
            }
            for (String v : seasons) out.add(new ChipItem(DIM_SEASON, v, v));
            for (String v : flowTypes) out.add(new ChipItem(DIM_FLOW, v, v));
            for (String v : publishStates) out.add(new ChipItem(DIM_PUB, v, v));
            return out;
        }

        public JSONObject toJson() throws Exception {
            JSONObject obj = new JSONObject();
            obj.put("sub", setToJson(subCategories));
            obj.put("third", setToJson(thirdCategories));
            obj.put("month", setToJson(months));
            obj.put("pub", setToJson(publishStates));
            obj.put("season", setToJson(seasons));
            obj.put("flow", setToJson(flowTypes));
            JSONObject fc = new JSONObject();
            for (Map.Entry<String, Set<String>> e : dynamicFacets.entrySet()) {
                if (e.getValue() != null && !e.getValue().isEmpty()) {
                    fc.put(e.getKey(), setToJson(e.getValue()));
                }
            }
            obj.put("facets", fc);
            obj.put("sortMode", sortMode == null ? "time_desc" : sortMode);
            obj.put("autoMemory", autoMemory);
            return obj;
        }

        public static CategoryFilterState fromJson(JSONObject obj) {
            CategoryFilterState st = new CategoryFilterState();
            if (obj == null) return st;
            readJsonSet(obj.optJSONArray("sub"), st.subCategories);
            readJsonSet(obj.optJSONArray("third"), st.thirdCategories);
            readJsonSet(obj.optJSONArray("month"), st.months);
            readJsonSet(obj.optJSONArray("pub"), st.publishStates);
            readJsonSet(obj.optJSONArray("season"), st.seasons);
            readJsonSet(obj.optJSONArray("flow"), st.flowTypes);
            JSONObject fc = obj.optJSONObject("facets");
            if (fc != null) {
                Iterator<String> it = fc.keys();
                while (it.hasNext()) {
                    String k = it.next();
                    Set<String> s = new LinkedHashSet<>();
                    readJsonSet(fc.optJSONArray(k), s);
                    if (!s.isEmpty()) st.dynamicFacets.put(k, s);
                }
            }
            String sm = obj.optString("sortMode", "time_desc");
            st.sortMode = (sm == null || sm.trim().isEmpty() || "default".equals(sm)) ? "time_desc" : sm;
            st.autoMemory = obj.optBoolean("autoMemory", true);
            return st;
        }
    }

    public static final class ChipItem {
        public final String dim;
        public final String value;
        public final String label;

        public ChipItem(String dim, String value, String label) {
            this.dim = dim;
            this.value = value;
            this.label = label;
        }
    }

    public static final class MemoryStore {
        private final Map<String, CategoryFilterState> slots = new LinkedHashMap<>();

        public CategoryFilterState getOrCreate(String categoryKey) {
            String key = normalizeKey(categoryKey);
            CategoryFilterState st = slots.get(key);
            if (st == null) {
                st = new CategoryFilterState();
                slots.put(key, st);
            }
            return st;
        }

        public void put(String categoryKey, CategoryFilterState state) {
            slots.put(normalizeKey(categoryKey), state == null ? new CategoryFilterState() : state.copy());
        }

        public void clearAll() {
            slots.clear();
        }

        public String toJson() {
            try {
                JSONObject root = new JSONObject();
                for (Map.Entry<String, CategoryFilterState> e : slots.entrySet()) {
                    CategoryFilterState st = e.getValue();
                    if (st == null) continue;
                    root.put(e.getKey(), st.toJson());
                }
                return root.toString();
            } catch (Exception ignored) {
                return "{}";
            }
        }

        public static MemoryStore fromJson(String raw) {
            MemoryStore store = new MemoryStore();
            if (raw == null || raw.trim().isEmpty()) return store;
            try {
                JSONObject root = new JSONObject(raw);
                Iterator<String> it = root.keys();
                while (it.hasNext()) {
                    String k = it.next();
                    JSONObject obj = root.optJSONObject(k);
                    if (obj != null) {
                        store.slots.put(normalizeKey(k), CategoryFilterState.fromJson(obj));
                    }
                }
            } catch (Exception ignored) {
            }
            return store;
        }

        private static String normalizeKey(String key) {
            if (key == null || key.trim().isEmpty() || WorkCategory.ALL.equals(key)) return "全部";
            return key.trim();
        }
    }

    public static int countFacet(List<OnlineWorkEntry> works, CategoryFilterState draft, String dim, String value) {
        if (works == null || works.isEmpty()) return 0;
        int cnt = 0;
        for (OnlineWorkEntry w : works) {
            if (!draft.matches(w, dim)) continue;
            if (DIM_SUB.equals(dim)) {
                if (nonEmptyOrUnlabeled(w.subCategory).equals(value)) cnt++;
            } else if (DIM_THIRD.equals(dim)) {
                if (nonEmptyOrUnlabeled(w.thirdCategory).equals(value)) cnt++;
            } else if (DIM_MONTH.equals(dim)) {
                if (nonEmptyOrUnlabeled(resolveMonth(w)).equals(value)) cnt++;
            } else if (DIM_PUB.equals(dim)) {
                String v = w.useCount > 0 ? PUB_PUBLISHED : PUB_UNPUBLISHED;
                if (v.equals(value)) cnt++;
            } else if (DIM_SEASON.equals(dim)) {
                if (nonEmptyOrUnlabeled(w.season).equals(value)) cnt++;
            } else if (DIM_FLOW.equals(dim)) {
                if (nonEmptyOrUnlabeled(w.flowType).equals(value)) cnt++;
            } else if (dim != null && dim.startsWith(DIM_FACET_PREFIX)) {
                String key = dim.substring(DIM_FACET_PREFIX.length());
                List<String> vals = w.facets != null ? w.facets.get(key) : null;
                if (vals == null || vals.isEmpty()) {
                    if (UNLABELED.equals(value)) cnt++;
                } else if (vals.contains(value)) {
                    cnt++;
                }
            }
        }
        return cnt;
    }

    public static List<String> distinctOptions(List<OnlineWorkEntry> works, String dim) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        boolean hasReal = false;
        for (OnlineWorkEntry w : works) {
            if (DIM_SUB.equals(dim)) {
                String raw = safeTrim(w.subCategory);
                if (!raw.isEmpty()) hasReal = true;
                String v = raw.isEmpty() ? UNLABELED : raw;
                counts.put(v, counts.getOrDefault(v, 0) + 1);
            } else if (DIM_THIRD.equals(dim)) {
                String raw = safeTrim(w.thirdCategory);
                if (!raw.isEmpty()) hasReal = true;
                String v = raw.isEmpty() ? UNLABELED : raw;
                counts.put(v, counts.getOrDefault(v, 0) + 1);
            } else if (DIM_FACET_PREFIX.equals(dim.length() >= DIM_FACET_PREFIX.length() ? dim.substring(0, DIM_FACET_PREFIX.length()) : "")) {
                String key = dim.substring(DIM_FACET_PREFIX.length());
                List<String> vals = w.facets != null ? w.facets.get(key) : null;
                if (vals == null || vals.isEmpty()) {
                    counts.put(UNLABELED, counts.getOrDefault(UNLABELED, 0) + 1);
                } else {
                    hasReal = true;
                    for (String val : vals) {
                        if (val != null && !val.trim().isEmpty()) {
                            counts.put(val, counts.getOrDefault(val, 0) + 1);
                        }
                    }
                }
            }
        }
        if ((DIM_SUB.equals(dim) || DIM_THIRD.equals(dim)) && !hasReal) {
            return Collections.emptyList();
        }
        List<String> out = new ArrayList<>(counts.keySet());
        out.sort((a, b) -> {
            if (UNLABELED.equals(a)) return 1;
            if (UNLABELED.equals(b)) return -1;
            int cmp = Integer.compare(counts.getOrDefault(b, 0), counts.getOrDefault(a, 0));
            return cmp != 0 ? cmp : a.compareTo(b);
        });
        return out;
    }

    public static String resolveMonth(OnlineWorkEntry work) {
        if (work == null) return "";
        if (work.month != null && !work.month.trim().isEmpty()) return work.month.trim();
        if (work.formattedDate != null && work.formattedDate.length() >= 7 && work.formattedDate.charAt(4) == '-') {
            String mm = work.formattedDate.substring(5, 7);
            if (mm.matches("\\d{2}")) {
                int m = Integer.parseInt(mm);
                if (m >= 1 && m <= 12) return mm + "月";
            }
        }
        return "";
    }

    public static String nonEmptyOrUnlabeled(String raw) {
        String s = safeTrim(raw);
        return s.isEmpty() ? UNLABELED : s;
    }

    private static String safeTrim(String s) {
        return s == null ? "" : s.trim();
    }

    private static JSONArray setToJson(Set<String> set) {
        JSONArray arr = new JSONArray();
        if (set != null) {
            for (String s : set) arr.put(s);
        }
        return arr;
    }

    private static void readJsonSet(JSONArray arr, Set<String> out) {
        if (arr == null) return;
        for (int i = 0; i < arr.length(); i++) {
            String s = arr.optString(i, "").trim();
            if (!s.isEmpty()) out.add(s);
        }
    }
}
