package com.zwm.gallery;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

public final class OnlineGalleryHostPinningTest {
    @Test
    public void pinnedHostRejectsDifferentIncomingHostId() {
        assertFalse(OnlineGalleryClient.shouldAcceptBeaconHost("host-pc-a", "host-pc-b"));
        assertTrue(OnlineGalleryClient.shouldAcceptBeaconHost("host-pc-a", "host-pc-a"));
    }

    @Test
    public void unpairedOrLegacyBeaconWithoutHostIdRemainsCompatible() {
        assertTrue(OnlineGalleryClient.shouldAcceptBeaconHost("", "host-pc-a"));
        assertTrue(OnlineGalleryClient.shouldAcceptBeaconHost(null, "host-pc-a"));
        assertTrue(OnlineGalleryClient.shouldAcceptBeaconHost("host-pc-a", ""));
        assertTrue(OnlineGalleryClient.shouldAcceptBeaconHost("host-pc-a", null));
    }

    @Test
    public void parseBeaconInfoExtractsUrlHostIdAndHostName() {
        String json = "{\"service\":\"DeviceShareHub-OnlineGallery\",\"type\":\"beacon\",\"v\":1,"
                + "\"port\":45835,\"url\":\"http://192.168.10.226:45835\",\"ip\":\"192.168.10.226\","
                + "\"hostId\":\"pc-a-uuid-1234\",\"hostName\":\"ZWM-PC\"}";
        OnlineGalleryClient.BeaconInfo info = OnlineGalleryClient.parseBeaconInfo(json);
        assertNotNull(info);
        assertEquals("http://192.168.10.226:45835", info.url);
        assertEquals("pc-a-uuid-1234", info.hostId);
        assertEquals("ZWM-PC", info.hostName);

        assertNull(OnlineGalleryClient.parseBeaconInfo("not-json"));
    }

    @Test
    public void mergeHostListsSupportsMultiHostAndRefreshesIpAndName() {
        long now = 1_000_000L;
        java.util.List<OnlineGalleryClient.HostRecord> saved = java.util.Arrays.asList(
                new OnlineGalleryClient.HostRecord("host-a", "旧电脑A", "http://192.168.10.226:45835", now - 120_000L, false),
                new OnlineGalleryClient.HostRecord("host-b", "电脑B", "http://192.168.10.88:45835", now - 5_000L, true)
        );
        java.util.List<OnlineGalleryClient.HostRecord> discovered = java.util.Arrays.asList(
                new OnlineGalleryClient.HostRecord("host-a", "我的主机A", "http://192.168.10.229:45835", now - 1_000L, true),
                new OnlineGalleryClient.HostRecord("host-c", "电脑C", "http://192.168.10.99:45835", now - 2_000L, true)
        );
        java.util.List<OnlineGalleryClient.HostRecord> merged = OnlineGalleryClient.mergeHostLists(saved, discovered, now);
        assertEquals(3, merged.size());
        assertEquals("host-a", merged.get(0).hostId);
        assertEquals("我的主机A", merged.get(0).hostName);
        assertEquals("http://192.168.10.229:45835", merged.get(0).url);
        assertTrue(merged.get(0).online);
        assertEquals("host-c", merged.get(1).hostId);
        assertEquals("host-b", merged.get(2).hostId);
    }

    @Test
    public void manualPinIgnoresUnsolicitedBeaconsFromOtherUrls() {
        assertTrue(OnlineGalleryClient.shouldIgnoreBeaconForManualPin(
                "http://192.168.10.226:27302", "http://192.168.10.226:45835"));
        assertFalse(OnlineGalleryClient.shouldIgnoreBeaconForManualPin(
                "http://192.168.10.226:27302", "http://192.168.10.226:27302"));
        assertFalse(OnlineGalleryClient.shouldIgnoreBeaconForManualPin(
                "", "http://192.168.10.226:45835"));
        assertFalse(OnlineGalleryClient.shouldIgnoreBeaconForManualPin(
                "http://127.0.0.1:45835", "http://192.168.10.226:45835"));
    }
}
