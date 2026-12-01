package com.zwm.gallery;

import static com.zwm.gallery.RemoteRelayProfile.Channel.*;
import static com.zwm.gallery.RemoteRelayProfile.TransportStrategy.*;
import static org.junit.Assert.assertEquals;
import static java.util.Arrays.asList;
import com.zwm.gallery.RemoteRelayProfile.Channel;
import java.util.EnumSet;
import java.util.List;
import org.junit.Test;

public class RemoteRelayRouteTest {
    private final List<Channel> saved = asList(P2P, R2, LAN, USB);
    private final EnumSet<Channel> all = EnumSet.allOf(Channel.class);

    @Test public void autoUsesSavedOrder() {
        assertEquals(saved, RemoteRelayProfile.planRoute(AUTO, saved, all));
    }

    @Test public void priorityMovesOnlySelectedChannel() {
        assertEquals(asList(USB,P2P,R2,LAN), RemoteRelayProfile.planRoute(USB_FIRST, saved, all));
        assertEquals(asList(LAN,P2P,R2,USB), RemoteRelayProfile.planRoute(LAN_FIRST, saved, all));
        assertEquals(saved, RemoteRelayProfile.planRoute(P2P_FIRST, saved, all));
        assertEquals(asList(R2,P2P,LAN,USB), RemoteRelayProfile.planRoute(R2_FIRST, saved, all));
    }

    @Test public void disabledPriorityAndFallbackAreSkipped() {
        assertEquals(asList(P2P,USB), RemoteRelayProfile.planRoute(R2_FIRST, saved, EnumSet.of(USB,P2P)));
    }

    @Test public void allOffHasNoFallback() {
        assertEquals(java.util.Collections.emptyList(), RemoteRelayProfile.planRoute(USB_FIRST, saved, EnumSet.noneOf(Channel.class)));
    }
}
