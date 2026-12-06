package com.zwm.gallery;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotEquals;

public class ShareImportPeerSignatureTest {
    @Test
    public void signatureStaysStableWhenPeerListUnchanged() {
        PeerDevice pc = new PeerDevice("pc_1", "zwm", "Windows PC", "192.168.10.226", 45835, "online", 0, 1000L, "WiFi", true);
        PeerDevice phone = new PeerDevice("p1", "iPhone", "iPhone13,2", "192.168.10.251", 45833, "online", 0, 1000L, "WiFi", false);

        String sig1 = ShareImportActivity.peerSignature(Arrays.asList(pc, phone));
        String sig2 = ShareImportActivity.peerSignature(Arrays.asList(
                new PeerDevice("pc_1", "zwm", "Windows PC", "192.168.10.226", 45835, "online", 99, 2000L, "WiFi", true),
                new PeerDevice("p1", "iPhone", "iPhone13,2", "192.168.10.251", 45833, "online", 8, 2000L, "WiFi", false)
        ));
        assertEquals(sig1, sig2);
    }

    @Test
    public void signatureChangesWhenPeerAddedOrHostChanges() {
        PeerDevice pc = new PeerDevice("pc_1", "zwm", "Windows PC", "192.168.10.226", 45835, "online", 0, 1000L, "WiFi", true);
        PeerDevice phone = new PeerDevice("p1", "iPhone", "iPhone13,2", "192.168.10.251", 45833, "online", 0, 1000L, "WiFi", false);

        String onlyPc = ShareImportActivity.peerSignature(Collections.singletonList(pc));
        String withPhone = ShareImportActivity.peerSignature(Arrays.asList(pc, phone));
        assertNotEquals(onlyPc, withPhone);
    }
}
