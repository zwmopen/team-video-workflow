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
}
