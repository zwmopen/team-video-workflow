package com.zwm.gallery;

import org.junit.Test;

import java.net.ConnectException;
import java.net.SocketTimeoutException;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public final class OnlineGalleryClientErrorMessageTest {
    @Test
    public void connectionFailureUsesGenericMessageWithoutAddress() {
        String message = OnlineGalleryClient.userFacingErrorMessage(new ConnectException(
                "failed to connect to /192.168.0.102 (port 45835) from /192.168.0.108 after 4000ms"));

        assertEquals("无法连接电脑", message);
        assertFalse(message.contains("192.168."));
    }

    @Test
    public void timeoutAndServerErrorsUseShortLabels() {
        assertEquals("连接超时", OnlineGalleryClient.userFacingErrorMessage(
                new SocketTimeoutException("timeout")));
        assertEquals("电脑服务暂不可用", OnlineGalleryClient.userFacingErrorMessage(
                new Exception("HTTP 503 Service Unavailable")));
        assertEquals("网络异常", OnlineGalleryClient.userFacingErrorMessage(null));
    }

    @Test
    public void approvalAndReadOnlyHelpersRecognizeHttp403ErrorCodes() {
        assertTrue(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "banned", "device_banned")));
        assertTrue(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "need approval", "device_approval_required")));
        assertTrue(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "mismatch", "device_key_mismatch")));
        assertTrue(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "pending", "approval_pending")));
        assertTrue(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "empty code", "")));

        assertFalse(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(403, "ro", "device_readonly")));
        assertFalse(OnlineGalleryClient.isApprovalRequired(
                new RemoteRelayClient.HttpStatusException(500, "err", "device_banned")));

        assertTrue(OnlineGalleryClient.isReadOnlyDenied(
                new RemoteRelayClient.HttpStatusException(403, "ro", "device_readonly")));
        assertFalse(OnlineGalleryClient.isReadOnlyDenied(
                new RemoteRelayClient.HttpStatusException(403, "banned", "device_banned")));
    }

    @Test
    public void aiEditErrorMessageDistinguishesPermissionsFromLanConnectFailure() {
        String readOnlyMsg = OnlineGalleryClient.formatAiEditErrorMessage(
                new RemoteRelayClient.HttpStatusException(403, "read only", "device_readonly"));
        assertTrue(readOnlyMsg.contains("只读"));
        assertTrue(readOnlyMsg.contains("可读可写"));
        assertFalse(readOnlyMsg.contains("局域网"));

        String bannedMsg = OnlineGalleryClient.formatAiEditErrorMessage(
                new RemoteRelayClient.HttpStatusException(403, "banned", "device_banned"));
        assertTrue(bannedMsg.contains("批准本机为「可读可写」"));
        assertFalse(bannedMsg.contains("局域网"));

        String approvalMsg = OnlineGalleryClient.formatAiEditErrorMessage(
                new RemoteRelayClient.HttpStatusException(403, "need approval", "device_approval_required"));
        assertTrue(approvalMsg.contains("批准本机为「可读可写」"));
        assertFalse(approvalMsg.contains("局域网"));

        String connectMsg = OnlineGalleryClient.formatAiEditErrorMessage(
                new ConnectException("failed to connect"));
        assertTrue(connectMsg.contains("无法连接电脑局域网服务"));
    }
}
