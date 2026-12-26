package com.zwm.gallery;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Represents a work item residing on the PC workspace (Online Mode).
 */
public final class OnlineWorkEntry {
    public final String id;
    public final String title;
    public final String destination;
    public final String stage;
    public final int useCount;
    public final int maxUses;
    public final boolean used;
    public final int remainingUses;
    public final String statusLabel;
    public final List<String> images;
    public final int imageCount;
    public String videoFilename = "";
    public Map<String, String> livePhotos = Collections.emptyMap();

    public boolean hasLivePhotos() {
        return livePhotos != null && !livePhotos.isEmpty();
    }
    public final String copyText;
    public final boolean hasCopyText;
    public final List<String> dispatchedTo;
    public final long updatedAt;
    /** 在线回收站专用：是否已被标记为垃圾样本 */
    public final boolean garbage;
    /** 在线回收站专用：人工垃圾备注（来自 quality_tag.json / manifest.json） */
    public final String garbageRemark;
    /** 电脑端作品文件夹的绝对路径（用于「复制路径」按钮） */
    public final String path;
    /** DSH-135: 首次分享时间戳（毫秒） */
    public final long firstSharedAtMs;
    /** DSH-135: 移入回收站倒计时过期时间戳（毫秒） */
    public final long expireAtMs;
    public final long lastUsedAtMs;
    /** DSH-135: 首发设备名称 */
    public final String originDevice;
    /** DSH-137: 已分发的版本标签列表（如 xhs_grass、douyin 等） */
    public final List<String> dispatchedVersions;

    public final String season;
    public final String flowType;
    public final List<String> tags;
    /** Generic multi-level hierarchy & dynamic facet metadata (zero hardcoded business rules). */
    public String categoryRaw = "";
    public String subCategory = "";
    public String thirdCategory = "";
    public String month = "";
    public Map<String, List<String>> facets = Collections.emptyMap();
    AlbumWorkLabels workLabels = AlbumWorkLabels.EMPTY;
    public final List<String> sourceImages;
    public final List<String> sourceNames;
    public final boolean hasSourceCompare;
    public final double maxSimilarity;
    public final String similarityTag;

    public final String pipelineBadge;
    public final String formattedDate;
    public final String imageCountText;

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, false, "", "", 0L, 0L, "", Collections.emptyList(),
                "四季通用", "精准流量团建", Collections.emptyList(),
                Collections.emptyList(), Collections.emptyList(), false, 0.0, "");
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, garbage, garbageRemark, "", 0L, 0L, "", Collections.emptyList(),
                "四季通用", "精准流量团建", Collections.emptyList(),
                Collections.emptyList(), Collections.emptyList(), false, 0.0, "");
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark, String path) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, garbage, garbageRemark, path, 0L, 0L, "", Collections.emptyList(),
                "四季通用", "精准流量团建", Collections.emptyList(),
                Collections.emptyList(), Collections.emptyList(), false, 0.0, "");
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark, String path,
                           long firstSharedAtMs, long expireAtMs, String originDevice, List<String> dispatchedVersions) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, garbage, garbageRemark, path, firstSharedAtMs, expireAtMs, originDevice, dispatchedVersions,
                "四季通用", "精准流量团建", Collections.emptyList(),
                Collections.emptyList(), Collections.emptyList(), false, 0.0, "");
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark, String path,
                           long firstSharedAtMs, long expireAtMs, String originDevice, List<String> dispatchedVersions,
                           String season, String flowType, List<String> tags,
                           List<String> sourceImages, List<String> sourceNames,
                           boolean hasSourceCompare, double maxSimilarity, String similarityTag,
                           String pipelineBadge, String formattedDate, String imageCountText) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, garbage, garbageRemark, path, firstSharedAtMs, expireAtMs,
                (firstSharedAtMs > 0 ? firstSharedAtMs : updatedAt), originDevice, dispatchedVersions,
                season, flowType, tags, sourceImages, sourceNames, hasSourceCompare, maxSimilarity, similarityTag,
                pipelineBadge, formattedDate, imageCountText);
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark, String path,
                           long firstSharedAtMs, long expireAtMs, long lastUsedAtMs, String originDevice, List<String> dispatchedVersions,
                           String season, String flowType, List<String> tags,
                           List<String> sourceImages, List<String> sourceNames,
                           boolean hasSourceCompare, double maxSimilarity, String similarityTag,
                           String pipelineBadge, String formattedDate, String imageCountText) {
        this.id = id;
        this.title = title == null ? "" : title;
        this.destination = destination == null ? "其他" : destination;
        this.stage = stage == null ? "" : stage;
        this.useCount = useCount;
        this.maxUses = maxUses <= 0 ? 2 : maxUses;
        this.used = used || useCount > 0;
        this.remainingUses = Math.max(0, remainingUses);
        this.statusLabel = statusLabel == null ? "" : statusLabel;
        this.images = images == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(images));
        this.imageCount = imageCount > 0 ? imageCount : this.images.size();
        this.copyText = copyText == null ? "" : copyText;
        this.hasCopyText = hasCopyText || !this.copyText.trim().isEmpty();
        this.dispatchedTo = dispatchedTo == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(dispatchedTo));
        this.updatedAt = updatedAt;
        this.garbage = garbage;
        this.garbageRemark = garbageRemark == null ? "" : garbageRemark;
        this.path = path == null ? "" : path;
        this.firstSharedAtMs = firstSharedAtMs;
        this.expireAtMs = expireAtMs;
        this.lastUsedAtMs = lastUsedAtMs > 0 ? lastUsedAtMs : (firstSharedAtMs > 0 ? firstSharedAtMs : updatedAt);
        this.originDevice = originDevice == null ? "" : originDevice;
        this.dispatchedVersions = dispatchedVersions == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(dispatchedVersions));
        this.season = season == null || season.trim().isEmpty() ? "四季通用" : season;
        this.flowType = flowType == null || flowType.trim().isEmpty() ? "精准流量团建" : flowType;
        this.tags = tags == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(tags));
        this.sourceImages = sourceImages == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(sourceImages));
        this.sourceNames = sourceNames == null ? Collections.emptyList() : Collections.unmodifiableList(new ArrayList<>(sourceNames));
        this.hasSourceCompare = hasSourceCompare;
        this.maxSimilarity = maxSimilarity;
        this.similarityTag = similarityTag == null ? "" : similarityTag;
        this.pipelineBadge = pipelineBadge == null || pipelineBadge.trim().isEmpty() ? "网页GPT" : pipelineBadge.trim();
        this.formattedDate = formattedDate == null || formattedDate.trim().isEmpty() ? "2026-10-20-10:20" : formattedDate.trim();
        this.imageCountText = imageCountText == null || imageCountText.trim().isEmpty() ? (this.imageCount + "图") : imageCountText.trim();
    }

    public OnlineWorkEntry(String id, String title, String destination, String stage,
                           int useCount, int maxUses, boolean used, int remainingUses,
                           String statusLabel, List<String> images, int imageCount,
                           String copyText, boolean hasCopyText, List<String> dispatchedTo,
                           long updatedAt, boolean garbage, String garbageRemark, String path,
                           long firstSharedAtMs, long expireAtMs, String originDevice, List<String> dispatchedVersions,
                           String season, String flowType, List<String> tags,
                           List<String> sourceImages, List<String> sourceNames,
                           boolean hasSourceCompare, double maxSimilarity, String similarityTag) {
        this(id, title, destination, stage, useCount, maxUses, used, remainingUses,
                statusLabel, images, imageCount, copyText, hasCopyText, dispatchedTo,
                updatedAt, garbage, garbageRemark, path, firstSharedAtMs, expireAtMs, originDevice, dispatchedVersions,
                season, flowType, tags, sourceImages, sourceNames, hasSourceCompare, maxSimilarity, similarityTag,
                "网页GPT", "2026-10-20-10:20", imageCount + "图");
    }

    public static OnlineWorkEntry fromJson(JSONObject json) {
        if (json == null) return null;
        String id = json.optString("id", "");
        String title = json.optString("title", id);
        String destination = json.optString("destination", "其他");
        String stage = json.optString("stage", "");
        int useCount = json.optInt("useCount", 0);
        int maxUses = json.optInt("maxUses", 2);
        boolean used = json.optBoolean("used", useCount > 0);
        int remainingUses = json.optInt("remainingUses", Math.max(0, maxUses - useCount));
        String statusLabel = json.optString("statusLabel", "");

        List<String> images = new ArrayList<>();
        JSONArray imgArr = json.optJSONArray("images");
        if (imgArr != null) {
            for (int i = 0; i < imgArr.length(); i++) {
                String img = imgArr.optString(i, "").trim();
                if (!img.isEmpty()) images.add(img);
            }
        }
        int imageCount = json.optInt("imageCount", images.size());
        String copyText = json.optString("copyText", "");
        boolean hasCopyText = json.optBoolean("hasCopyText", !copyText.trim().isEmpty());

        List<String> dispatchedTo = new ArrayList<>();
        JSONArray dispArr = json.optJSONArray("dispatchedTo");
        if (dispArr != null) {
            for (int i = 0; i < dispArr.length(); i++) {
                String d = dispArr.optString(i, "").trim();
                if (!d.isEmpty()) dispatchedTo.add(d);
            }
        }
        // The shelf sorts by creation/production time; updatedAt remains a
        // backward-compatible fallback for older server responses and caches.
        long updatedAt = json.optLong("createdAtMs", 0L);
        if (updatedAt <= 0) updatedAt = json.optLong("updatedAt", 0L);
        if (updatedAt > 0 && updatedAt < 10000000000L) updatedAt *= 1000L;

        // 在线回收站接口会在每套作品上挂一个 garbage 对象：
        // {"marked": bool, "remark": str, "markedBy": str, "markedAt": str}
        boolean garbage = false;
        String garbageRemark = "";
        JSONObject garbageObj = json.optJSONObject("garbage");
        if (garbageObj != null) {
            garbage = garbageObj.optBoolean("marked", false);
            garbageRemark = garbageObj.optString("remark", "").trim();
        }

        long firstSharedAtMs = json.optLong("firstSharedAtMs", 0L);
        long expireAtMs = json.optLong("expireAtMs", 0L);
        long lastUsedAtMs = json.optLong("lastUsedAtMs", 0L);
        String originDevice = json.optString("originDevice", "");
        List<String> dispatchedVersions = new ArrayList<>();
        JSONArray versArr = json.optJSONArray("dispatchedVersions");
        if (versArr != null) {
            for (int i = 0; i < versArr.length(); i++) {
                String v = versArr.optString(i, "").trim();
                if (!v.isEmpty()) dispatchedVersions.add(v);
            }
        }

        String season = json.optString("season", "四季通用");
        String flowType = json.optString("flowType", "精准流量团建");
        List<String> tags = new ArrayList<>();
        JSONArray tagArr = json.optJSONArray("tags");
        if (tagArr != null) {
            for (int i = 0; i < tagArr.length(); i++) {
                String t = tagArr.optString(i, "").trim();
                if (!t.isEmpty()) tags.add(t);
            }
        }

        List<String> sourceImages = new ArrayList<>();
        JSONArray srcImgArr = json.optJSONArray("sourceImages");
        if (srcImgArr != null) {
            for (int i = 0; i < srcImgArr.length(); i++) {
                String s = srcImgArr.optString(i, "").trim();
                // Keep empty slots.  The server array is page-aligned with `images`;
                // dropping a missing P1 would shift every later source onto the
                // wrong output page and surface as "无素材原片" on another page.
                sourceImages.add(s);
            }
        }

        List<String> sourceNames = new ArrayList<>();
        JSONArray srcNameArr = json.optJSONArray("sourceNames");
        if (srcNameArr != null) {
            for (int i = 0; i < srcNameArr.length(); i++) {
                String n = srcNameArr.optString(i, "").trim();
                sourceNames.add(n);
            }
        }

        boolean hasSourceCompare = json.optBoolean("hasSourceCompare", false);
        if (!hasSourceCompare) {
            for (String source : sourceImages) {
                if (source != null && !source.isEmpty()) {
                    hasSourceCompare = true;
                    break;
                }
            }
        }
        double maxSimilarity = json.optDouble("maxSimilarity", 0.0);
        String similarityTag = json.optString("similarityTag", "");

        String pipelineBadge = json.optString("pipelineBadge", "").trim();
        if (pipelineBadge.isEmpty()) {
            String pl = json.optString("pipeline", "");
            String f = (title + " " + id).toUpperCase();
            if (f.contains("CODEX") || pl.contains("Codex") || f.contains("本地")) {
                pipelineBadge = "本地GPT";
            } else if (f.contains("ZWMRPG") || f.contains("CDP-A") || f.contains("GPT-A") || f.contains("账号1")) {
                pipelineBadge = "在线GPT-zwmrpg";
            } else if (f.contains("ORLANDOCARDOZO706") || f.contains("ORLANDO")) {
                pipelineBadge = "在线GPT-orlando";
            } else if (f.contains("Z X") || f.contains("账号3")) {
                pipelineBadge = "在线GPT-zx";
            } else if (f.contains("CDP-B") || f.contains("GPT-B") || f.contains("账号2")) {
                pipelineBadge = "在线GPT-B";
            } else {
                pipelineBadge = "在线GPT";
            }
        }

        String formattedDate = json.optString("formattedDate", "").trim();
        if (formattedDate.isEmpty() && updatedAt > 0) {
            java.text.SimpleDateFormat sdf = new java.text.SimpleDateFormat("yyyy-MM-dd-HH:mm", java.util.Locale.CHINA);
            formattedDate = sdf.format(new java.util.Date(updatedAt));
        }
        if (formattedDate.isEmpty()) formattedDate = "2026-10-20-10:20";

        String imageCountText = json.optString("imageCountText", "").trim();
        if (imageCountText.isEmpty()) {
            imageCountText = imageCount + "图";
        }

        OnlineWorkEntry entry = new OnlineWorkEntry(id, title, destination, stage, useCount, maxUses,
                used, remainingUses, statusLabel, images, imageCount, copyText,
                hasCopyText, dispatchedTo, updatedAt, garbage, garbageRemark,
                json.optString("path", ""), firstSharedAtMs, expireAtMs, lastUsedAtMs, originDevice, dispatchedVersions,
                season, flowType, tags, sourceImages, sourceNames, hasSourceCompare, maxSimilarity, similarityTag,
                pipelineBadge, formattedDate, imageCountText);
        entry.workLabels = new AlbumWorkLabels(json.optJSONObject("workLabels"));
        entry.videoFilename = json.optString("videoFilename", "");
        entry.categoryRaw = json.optString("categoryRaw", "").trim();
        entry.subCategory = json.optString("subCategory", "").trim();
        entry.thirdCategory = json.optString("thirdCategory", "").trim();
        entry.month = json.optString("month", "").trim();
        JSONObject facetsObj = json.optJSONObject("facets");
        if (facetsObj != null && facetsObj.length() > 0) {
            Map<String, List<String>> facetMap = new LinkedHashMap<>();
            Iterator<String> fKeys = facetsObj.keys();
            while (fKeys.hasNext()) {
                String fk = fKeys.next();
                JSONArray farr = facetsObj.optJSONArray(fk);
                List<String> fvals = new ArrayList<>();
                if (farr != null) {
                    for (int i = 0; i < farr.length(); i++) {
                        String fv = farr.optString(i, "").trim();
                        if (!fv.isEmpty()) fvals.add(fv);
                    }
                }
                facetMap.put(fk, Collections.unmodifiableList(fvals));
            }
            entry.facets = Collections.unmodifiableMap(facetMap);
        }
        JSONObject liveObj = json.optJSONObject("livePhotos");
        if (liveObj != null && liveObj.length() > 0) {
            Map<String, String> liveMap = new LinkedHashMap<>();
            Iterator<String> keys = liveObj.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                String v = liveObj.optString(k, "").trim();
                if (k != null && !k.isEmpty() && !v.isEmpty()) {
                    liveMap.put(k, v);
                }
            }
            if (!liveMap.isEmpty()) {
                entry.livePhotos = Collections.unmodifiableMap(liveMap);
            }
        }
        return entry;
    }
}
