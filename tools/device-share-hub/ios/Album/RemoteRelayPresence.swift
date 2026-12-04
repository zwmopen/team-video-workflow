import Foundation

/// Re-authenticates and publishes relay presence only after a profile was enrolled.
final class RemoteRelayPresence {
    var onInbox: ((RemoteRelayClient.Session, [RemoteRelayTask]) -> Void)?
    var onP2PSessions: ((RemoteRelayClient.Session, [[String: Any]]) -> Void)?
    var inventoryProvider: (() -> [String: Any])?
    private let queue = DispatchQueue(label: "com.zwm.album.remote-presence")
    private var timer: DispatchSourceTimer?
    private var session: RemoteRelayClient.Session?
    private var profileKey = ""
    private var retryAfter: TimeInterval = 0
    private var failureDelay: TimeInterval = 0

    private var routeObserver: NSObjectProtocol?

    func start() {
        queue.async { [weak self] in
            guard let self = self, self.timer == nil else { return }
            let timer = DispatchSource.makeTimerSource(queue: self.queue)
            timer.schedule(deadline: .now(), repeating: .seconds(120), leeway: .seconds(10))
            timer.setEventHandler { [weak self] in self?.tick() }
            timer.resume()
            self.timer = timer
        }
        if routeObserver == nil {
            routeObserver = NotificationCenter.default.addObserver(
                forName: OnlineGalleryClient.routeChanged, object: nil, queue: nil
            ) { [weak self] _ in
                self?.queue.async { [weak self] in
                    self?.retryAfter = 0
                    self?.tick()
                }
            }
        }
    }

    func stop() {
        if let observer = routeObserver {
            NotificationCenter.default.removeObserver(observer)
            routeObserver = nil
        }
        queue.async { [weak self] in
            self?.timer?.cancel()
            self?.timer = nil
            self?.session = nil
        }
    }

    private func tick() {
        if OnlineGalleryClient.shared.isLanHealthyRecently() {
            session = nil
            retryAfter = 0
            failureDelay = 0
            return
        }
        guard let profile = RemoteRelayProfile.load(),
              TransferChannelPreferences.isEnabled(.p2p) || TransferChannelPreferences.isEnabled(.r2) else {
            session = nil
            profileKey = ""
            retryAfter = 0
            failureDelay = 0
            return
        }
        let nextProfileKey = "\(profile.endpoint)\n\(profile.certificateSignature)\n"
            + (profile.certificate["deviceId"] as? String ?? "")
        if nextProfileKey != profileKey {
            profileKey = nextProfileKey
            session = nil
            retryAfter = 0
            failureDelay = 0
        }
        let now = Date().timeIntervalSince1970
        if now < retryAfter { return }
        do {
            var current = session
            if current == nil || current!.expired
                || current!.endpoint != profile.endpoint
                || current!.deviceId != (profile.certificate["deviceId"] as? String ?? "") {
                current = try RemoteRelayClient.createSession(
                    endpoint: profile.endpoint,
                    certificate: profile.certificate,
                    certificateSignature: profile.certificateSignature
                )
                session = current
            }
            if let current = current {
                try RemoteRelayClient.heartbeat(current, inventory: inventoryProvider?() ?? [:])
                let rawTransfers = try RemoteRelayClient.inbox(current)
                let nowMs = Int64(Date().timeIntervalSince1970 * 1000)
                let tasks = rawTransfers.compactMap { object -> RemoteRelayTask? in
                    guard let task = try? RemoteRelayTask.parse(
                        object, expectedRecipientId: current.deviceId, nowMs: nowMs
                    ), !task.expired(at: nowMs) else { return nil }
                    return task
                }
                onInbox?(current, tasks)
                if TransferChannelPreferences.isEnabled(.p2p),
                   let p2pSessions = try? RemoteRelayClient.p2pSessions(current) {
                    onP2PSessions?(current, p2pSessions)
                }
            }
            retryAfter = 0
            failureDelay = 0
        } catch {
            session = nil
            failureDelay = min(15 * 60, failureDelay <= 0 ? 30 : failureDelay * 2)
            retryAfter = now + failureDelay
        }
    }
}
