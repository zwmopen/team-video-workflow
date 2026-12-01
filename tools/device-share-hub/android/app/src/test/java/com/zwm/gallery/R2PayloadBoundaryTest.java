package com.zwm.gallery;

import java.io.*;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;
import org.junit.*;
import org.junit.rules.TemporaryFolder;
import static org.junit.Assert.*;

public class R2PayloadBoundaryTest {
    @Rule public TemporaryFolder temp = new TemporaryFolder();
    private final AtomicBoolean enabled = new AtomicBoolean(true);
    private final List<String> requests = new CopyOnWriteArrayList<>();
    private ServerSocket relay;
    private Thread worker;
    private volatile Exception fixtureFailure;
    private RemoteRelayClient.Session session;
    private final byte[] response = "{\"ok\":true}".getBytes(StandardCharsets.UTF_8);

    @Before public void startRelay() throws Exception {
        relay = new ServerSocket();
        relay.bind(new InetSocketAddress("127.0.0.1", 0));
        worker = new Thread(() -> {
            try {
                while (!relay.isClosed()) {
                    try (Socket socket = relay.accept()) {
                        socket.setSoTimeout(3000);
                        BufferedReader in = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.ISO_8859_1));
                        String[] request = in.readLine().split(" ");
                        int length = 0;
                        for (String line; !(line = in.readLine()).isEmpty();) {
                            if (line.regionMatches(true, 0, "Content-Length:", 0, 15)) {
                                length = Integer.parseInt(line.substring(15).trim());
                            }
                        }
                        while (length-- > 0) if (in.read() < 0) throw new EOFException();
                        requests.add(request[0] + " " + request[1]);
                        OutputStream out = socket.getOutputStream();
                        out.write(("HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: " + response.length + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
                        out.write(response);
                        out.flush();
                    }
                }
            } catch (Exception e) { if (!relay.isClosed()) fixtureFailure = e; }
        }, "test-loopback-relay");
        worker.setDaemon(true);
        worker.start();
        session = new RemoteRelayClient.Session(enabled::get, "http://127.0.0.1:" + relay.getLocalPort(),
                "workspace", "device", "test-token", Long.MAX_VALUE);
    }

    @After public void stopRelay() throws Exception {
        if (relay != null) relay.close();
        if (worker != null) {
            worker.join(5000);
            assertFalse("relay thread did not stop", worker.isAlive());
        }
        if (fixtureFailure != null) throw fixtureFailure;
    }

    @Test public void disablingExistingSessionStopsPayloadBeforeAnyNewRequest() throws Exception {
        assertArrayEquals(response, RemoteRelayClient.downloadCatalogThumb(session, "preview"));
        enabled.set(false);
        File dest = new File(temp.getRoot(), "photo.jpg");
        assertThrows(IllegalStateException.class, () -> RemoteRelayClient.downloadCatalogThumb(session, "preview"));
        assertThrows(IllegalStateException.class, () -> RemoteRelayClient.pullCatalogOriginal(session, "work", "photo.jpg", dest));
        assertThrows(IllegalStateException.class, () -> RemoteRelayClient.downloadTransferObject(session, "transfer", 0, 0, "", dest));
        assertEquals(Arrays.asList("GET /v1/catalog/thumbs/preview"), requests);
        assertFalse(dest.exists());
    }

    @Test public void disabledPayloadStillAllowsPresenceAndP2pSignaling() throws Exception {
        enabled.set(false);
        RemoteRelayClient.heartbeat(session, null);
        assertTrue(RemoteRelayClient.p2pRequest(session, "", new JSONObject()).getBoolean("ok"));
        assertEquals(Arrays.asList("POST /v1/presence", "POST /v1/p2p/sessions"), requests);
    }
}
