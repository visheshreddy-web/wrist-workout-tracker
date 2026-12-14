import Foundation
import SwiftUI
import UIKit
import WhoopBLE

@MainActor
final class RecorderModel: ObservableObject {
    enum Phase: Equatable { case idle, connecting, recording, stopping }

    @Published var phase: Phase = .idle
    @Published var status = "Ready"
    @Published var bandName: String?
    @Published var rate: Double = 0
    @Published var samples = 0
    @Published var startedAt: Date?
    @Published var markers = 0
    @Published var heartRate = 0
    @Published var dataGapWarning = false
    @Published var heartStatus = ""
    @Published var live = LiveMotion.Snapshot()
    @Published var recordings: [URL] = []
    @Published var bandFilter: String {
        didSet { UserDefaults.standard.set(bandFilter, forKey: "bandFilter") }
    }

    private let client = WhoopBleClient()
    private let scanner = BandScanner()
    private var device: WhoopDevice?
    private var writer: SessionWriter?
    private var markerWriter: MarkerWriter?
    private var heartWriter: HeartWriter?
    private var heartTask: Task<Void, Never>?
    private var streamTask: Task<Void, Never>?
    private var monitorTask: Task<Void, Never>?
    private var liveTask: Task<Void, Never>?
    private let motion = LiveMotion()

    static var recordingsDir: URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("recordings", isDirectory: true)
    }

    init() {
        bandFilter = UserDefaults.standard.string(forKey: "bandFilter") ?? ""
        refreshRecordings()
    }

    // MARK: Start / Stop

    func start() async {
        guard phase == .idle else { return }
        guard !bandFilter.trimmingCharacters(in: .whitespaces).isEmpty else {
            status = "Enter the last digits of your band's Bluetooth name (shown as \"W 5C00…\") first."
            return
        }
        phase = .connecting
        dataGapWarning = false

        guard await ensureConnected() else { phase = .idle; return }

        do {
            let w = try SessionWriter(directory: Self.recordingsDir)
            writer = w
            markerWriter = MarkerWriter(for: w.url)
            heartWriter = HeartWriter(for: w.url)
        } catch {
            status = "Could not create file: \(error.localizedDescription)"
            phase = .idle
            return
        }

        // Subscribe before starting: samples are not replayed.
        let w = writer!
        let m = motion
        await m.reset()
        live = LiveMotion.Snapshot()
        streamTask = Task.detached { [client] in
            for await s in client.imuSamples() where !s.isHistorical {
                await w.record(s)
                await m.add(s)
            }
        }
        // Heart rate + RR intervals come on the realtime stream, which IMU streaming also switches on.
        let hw = heartWriter!
        heartTask = Task.detached { [client] in
            for await r in client.realtimeSamples() { await hw.record(r) }
        }
        do {
            try await client.startImuStreaming()
        } catch {
            status = "Start failed: \(error.localizedDescription)"
            await stop()
            return
        }

        samples = 0; markers = 0
        startedAt = Date()
        phase = .recording
        status = "Recording"
        UIApplication.shared.isIdleTimerDisabled = true
        startMonitor()
        startLiveUpdates()
    }

    func stop() async {
        guard phase == .recording || phase == .connecting else { return }
        phase = .stopping
        monitorTask?.cancel(); monitorTask = nil
        liveTask?.cancel(); liveTask = nil
        await client.stopStreaming()
        streamTask?.cancel(); streamTask = nil
        heartTask?.cancel(); heartTask = nil
        await heartWriter?.finish()
        heartWriter = nil
        heartRate = 0
        heartStatus = ""
        if let w = writer {
            await w.finish()
            samples = await w.total
        }
        writer = nil; markerWriter = nil
        startedAt = nil
        rate = 0
        UIApplication.shared.isIdleTimerDisabled = false
        phase = .idle
        status = samples > 0 ? "Saved \(samples) samples" : "Stopped (no data)"
        refreshRecordings()
    }

    func addMarker(_ label: String) {
        guard let m = markerWriter else { return }
        markers += 1
        Task { await m.add(label) }
    }

    /// Zeroes the live rep count, e.g. right before a set.
    func resetReps() {
        let m = motion
        Task { await m.resetCount() }
    }

    /// Refreshes the live chart and rep count ten times a second.
    private func startLiveUpdates() {
        let m = motion
        liveTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 100_000_000)
                let snap = await m.snapshot()
                self?.live = snap
            }
        }
    }

    /// Re-sends the band's "heart rate on" command (0x03 with the enable argument).
    /// Safe to repeat: the argument switches heart rate on, it does not toggle it.
    private func requestHeartRate() {
        client.sendRawCommand(0x03, arguments: Data([0x01, 0x01, 0x00, 0x00, 0x00]))
    }

    // MARK: Connection

    private func ensureConnected() async -> Bool {
        if device == nil {
            for attempt in 1...5 {
                status = "Looking for band \"\(bandFilter)\" (\(attempt)/5)…"
                let r = await scanner.find(nameFilter: bandFilter, seconds: 6)
                if let err = r.error { status = err; return false }
                guard let match = r.match else {
                    if !r.all.isEmpty {
                        status = "Saw \(r.all.map(\.name).joined(separator: ", ")), none match \"\(bandFilter)\""
                    }
                    continue
                }
                // Only ever talk to the chosen band, never another band nearby.
                client.setPreferredDevice(match.id)
                status = "Found \(match.name). Connecting…"
                if let d = await client.discover(), d.id == match.id {
                    device = d
                    bandName = match.name
                    break
                }
            }
        }
        guard let device else {
            status = "Band \"\(bandFilter)\" not found. Charged, nearby, and not paired to the WHOOP app?"
            return false
        }
        do {
            if client.state != .ready && client.state != .streaming {
                status = "Connecting to \(bandName ?? "band")…"
                try await client.connect(to: device)
            }
            return true
        } catch {
            status = "Connect failed: \(error.localizedDescription)"
            return false
        }
    }

    /// Updates the UI once a second and re-starts the stream if data stops for 15 s.
    private func startMonitor() {
        monitorTask = Task { [weak self] in
            var lastRestart = Date()
            var lastHeartRequest = Date()
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                guard let self, let w = self.writer else { continue }
                self.samples = await w.total
                self.rate = await w.rate
                if let hw = self.heartWriter {
                    let lastHeart = await hw.lastHeartAt
                    let lastPacket = await hw.lastPacketAt
                    let since = self.startedAt ?? Date()
                    let heartAge = Date().timeIntervalSince(lastHeart ?? since)
                    let lastRate = await hw.lastHeartRate
                    self.heartRate = heartAge < 10 ? lastRate : 0
                    if heartAge < 10 {
                        self.heartStatus = ""
                    } else if let lastPacket, Date().timeIntervalSince(lastPacket) < 10 {
                        self.heartStatus = "Band sends no heart reading. Tighten the strap so the sensor touches skin."
                    } else {
                        self.heartStatus = "Waiting for heart rate…"
                    }
                    // Ask the band again if heart rate has been missing for 15 s.
                    if heartAge > 15, Date().timeIntervalSince(lastHeartRequest) > 15 {
                        lastHeartRequest = Date()
                        self.requestHeartRate()
                    }
                }
                let last = await w.lastSampleAt ?? self.startedAt ?? Date()
                let silent = Date().timeIntervalSince(last)
                self.dataGapWarning = silent > 5
                if silent > 15, Date().timeIntervalSince(lastRestart) > 15 {
                    lastRestart = Date()
                    self.status = "No data for \(Int(silent)) s. Reconnecting…"
                    if await self.ensureConnected() {
                        try? await self.client.startImuStreaming()
                        self.status = "Recording"
                    }
                }
            }
        }
    }

    // MARK: Files

    func refreshRecordings() {
        let urls = (try? FileManager.default.contentsOfDirectory(
            at: Self.recordingsDir, includingPropertiesForKeys: [.creationDateKey])) ?? []
        recordings = urls.filter { $0.pathExtension == "csv" && !$0.lastPathComponent.contains(".markers")
                && !$0.lastPathComponent.contains(".heart") }
            .sorted { $0.lastPathComponent > $1.lastPathComponent }
    }

    /// The recording plus its markers and heart files, for sharing.
    func companionFiles(for recording: URL) -> [URL] {
        ["markers.csv", "heart.csv"].map { recording.deletingPathExtension().appendingPathExtension($0) }
            .filter { FileManager.default.fileExists(atPath: $0.path) }
    }

    func markersFile(for recording: URL) -> URL? {
        let m = recording.deletingPathExtension().appendingPathExtension("markers.csv")
        return FileManager.default.fileExists(atPath: m.path) ? m : nil
    }

    func delete(_ url: URL) {
        try? FileManager.default.removeItem(at: url)
        companionFiles(for: url).forEach { try? FileManager.default.removeItem(at: $0) }
        refreshRecordings()
    }
}
