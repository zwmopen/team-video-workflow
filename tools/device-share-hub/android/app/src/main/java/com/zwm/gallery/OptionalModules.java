package com.zwm.gallery;

/**
 * Runtime detection and edition helpers for optional heavyweight modules
 * (WebRTC cross-network P2P and native C++ image processing).
 */
final class OptionalModules {
    private static volatile Boolean cachedWebRtcAvailable;

    private OptionalModules() {}

    static boolean hasWebRtc() {
        Boolean cached = cachedWebRtcAvailable;
        if (cached != null) return cached;
        boolean ok = !BuildConfig.DSH_EXCLUDE_WEBRTC;
        if (ok) {
            try {
                Class.forName("org.webrtc.PeerConnectionFactory");
            } catch (Throwable ignored) {
                ok = false;
            }
        }
        cachedWebRtcAvailable = ok;
        return ok;
    }

    static boolean hasImageProcessing() {
        return ImageProcessing.isAvailable();
    }

    static boolean isLiteEdition() {
        return !hasWebRtc() || !hasImageProcessing();
    }

    static String editionTitle() {
        return isLiteEdition() ? "极速轻量版" : "完整增强版";
    }

    static String editionSummary() {
        return isLiteEdition()
                ? "约 1.5 MB · 核心功能齐全，需要时可按需下载增强组件"
                : "已含 WebRTC 跨网直连与本地图片加工";
    }

    static boolean isEditionSwitchTag(String version) {
        return version != null && (version.endsWith("-full") || version.endsWith("-lite"));
    }

    static String stripEditionTag(String version) {
        if (version == null) return "";
        if (version.endsWith("-full")) return version.substring(0, version.length() - 5);
        if (version.endsWith("-lite")) return version.substring(0, version.length() - 5);
        return version;
    }

    static boolean matchesEditionTag(String version) {
        if (version == null) return false;
        if (version.endsWith("-full")) return !isLiteEdition();
        if (version.endsWith("-lite")) return isLiteEdition();
        return false;
    }
}
