package com.zwm.gallery;

import android.os.SystemClock;
import android.util.Log;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;
import org.json.JSONArray;
import org.json.JSONObject;

/** Receives relay notifications and reconciles through HTTP after reconnect or missed events. */
public final class RemoteRelayPresence {
    private static final int PEERS = 1, INBOX = 2;
    private final OnlineService service;
    private volatile Thread worker;
    private volatile boolean active;

    public RemoteRelayPresence(OnlineService service) { this.service = service; }

    public synchronized void start() {
        if (active) return;
        active = true;
        worker = new Thread(this::runLoop, "RemoteRelayPresence");
        worker.setDaemon(true);
        worker.start();
    }

    public synchronized void stop() {
        active = false;
        if (worker != null) worker.interrupt();
    }

    private void runLoop() {
        Thread owner = Thread.currentThread();
        RelayPollSchedule cadence = new RelayPollSchedule();
        RemoteRelayClient.Session session = null;
        NotificationSocket events = null;
        AndroidP2pReceiver receiver = null;
        String lastId = "";
        long nextSocketAt = 0;
        int reconnects = 0;
        int failures = 0;
        try {
            while (active && worker == owner && !owner.isInterrupted() && service.isServiceRunning()) {
                try {
                    boolean remoteActive = RemoteRelayProfile.isEnrolled(service)
                            && !OnlineGalleryClient.isLanHealthyRecently()
                            && (RemoteRelayProfile.isChannelEnabled(service, RemoteRelayProfile.Channel.P2P)
                                || RemoteRelayProfile.isChannelEnabled(service, RemoteRelayProfile.Channel.R2));
                    if (!remoteActive) {
                        if (events != null) events.cancel();
                        events = null;
                        session = null;
                        if (receiver != null) receiver.cancel();
                        receiver = null;
                        cadence = new RelayPollSchedule();
                        long sleepMs = OnlineGalleryClient.isLanHealthyRecently()
                                ? 30_000
                                : (RemoteRelayProfile.isEnrolled(service) ? 60_000 : 12_000);
                        Thread.sleep(sleepMs);
                        continue;
                    }
                    RemoteRelayClient.Session latest = RemoteRelayClient.ensureSession(service);
                    long now = SystemClock.elapsedRealtime();
                    if (session == null || !session.token.equals(latest.token)) {
                        if (events != null) events.cancel();
                        events = null;
                        session = latest;
                        nextSocketAt = 0;
                        reconnects = 0;
                        cadence = new RelayPollSchedule();
                    }
                    if (events != null && events.closed) {
                        if (events.ready) reconnects = 0;
                        events.cancel();
                        events = null;
                        nextSocketAt = now + RelayPollSchedule.backoff(reconnects++);
                    }
                    if (events == null && now >= nextSocketAt) {
                        events = new NotificationSocket(session.workspaceId);
                        events.socket = RemoteRelayClient.openPresenceSocket(session, events);
                    }
                    boolean socketReady = events != null && events.ready && !events.closed;
                    int pending = events == null ? 0 : events.pending.getAndSet(0);
                    if (cadence.heartbeat(now, socketReady)) {
                        RemoteRelayClient.heartbeat(session, service.buildPublicDeviceInfo());
                    }
                    if (OnlineService.isAutoReceiveEnabled(service)) {
                        if (OptionalModules.hasWebRtc()
                                && cadence.peers(now, socketReady, (pending & PEERS) != 0, receiver != null && !receiver.isClosed())) {
                            JSONArray peers = RemoteRelayClient.p2pRequest(session, "", null).optJSONArray("sessions");
                            for (int i = 0; peers != null && i < peers.length(); i++) {
                                JSONObject item = peers.getJSONObject(i);
                                String id = item.optString("sessionId");
                                if (AndroidP2pReceiver.safeId(id) && !id.equals(lastId)
                                        && session.deviceId.equals(item.optString("responderDeviceId"))
                                        && "webrtc-datachannel-v1".equals(item.optString("protocol"))
                                        && "work".equals(item.optString("contentKind", "work"))
                                        && !"closed".equals(item.optString("state"))
                                        && !"failed".equals(item.optString("state"))) {
                                    receiver = new AndroidP2pReceiver(service, session, item);
                                    lastId = id;
                                    break;
                                }
                            }
                        }
                        if (cadence.inbox(SystemClock.elapsedRealtime(), socketReady, (pending & INBOX) != 0)) {
                            RemoteRelayTask.processInbox(service, session);
                        }
                    } else {
                        cadence.receivingDisabled();
                        if (receiver != null) receiver.cancel();
                        receiver = null;
                    }
                    failures = 0;
                    if (events == null) Thread.sleep(1_500);
                    else events.wake.tryAcquire(socketReady ? 1_500 : 1_000, TimeUnit.MILLISECONDS);
                } catch (InterruptedException interrupted) {
                    break;
                } catch (Exception failure) {
                    if (failures == 0) Log.w("RemoteRelayPresence", "Relay unavailable: " + failure.getClass().getSimpleName());
                    cadence = new RelayPollSchedule();
                    try { Thread.sleep(RelayPollSchedule.backoff(failures++)); }
                    catch (InterruptedException interrupted) { break; }
                }
            }
        } finally {
            if (events != null) events.cancel();
            if (receiver != null) receiver.cancel();
        }
    }

    private static final class NotificationSocket extends WebSocketListener {
        final String workspaceId;
        final Semaphore wake = new Semaphore(0);
        final AtomicInteger pending = new AtomicInteger();
        volatile boolean ready, closed;
        WebSocket socket;

        NotificationSocket(String workspaceId) { this.workspaceId = workspaceId; }

        private synchronized void notifyLoop() {
            if (wake.availablePermits() == 0) wake.release();
        }

        @Override public void onMessage(WebSocket socket, String message) {
            try {
                JSONObject event = new JSONObject(message);
                switch (event.optString("type")) {
                    case "ready":
                        ready = true;
                        pending.getAndUpdate(flags -> flags | PEERS | INBOX);
                        break;
                    case "p2p-session-ready":
                        pending.getAndUpdate(flags -> flags | PEERS);
                        break;
                    case "transfer-ready":
                        pending.getAndUpdate(flags -> flags | INBOX);
                        break;
                    case "catalog-pull-ready":
                        CatalogPullReadySignal.notifyReady(workspaceId, event.optString("pullId"));
                        return;
                    default: return;
                }
                notifyLoop();
            } catch (org.json.JSONException ignored) {}
        }

        @Override public void onClosing(WebSocket socket, int code, String reason) {
            closed = true;
            socket.cancel();
            notifyLoop();
        }

        @Override public void onFailure(WebSocket socket, Throwable failure, Response response) {
            closed = true;
            notifyLoop();
        }

        void cancel() {
            closed = true;
            if (socket != null) socket.cancel();
        }
    }
}
