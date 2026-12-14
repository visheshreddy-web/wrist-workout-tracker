import Foundation
import WhoopBLE

/// Writes IMU samples to CSV (same format as the Mac recorder) and keeps live stats.
actor SessionWriter {
    let url: URL
    private let handle: FileHandle
    private var buffer = Data()
    private var lastFlush = Date()

    private(set) var total = 0
    private(set) var lastSampleAt: Date?
    private var windowCount = 0
    private var windowStart = Date()
    private(set) var rate: Double = 0

    // Per-sample timing from the band's own frame clock (exact even when its wall clock is wrong).
    private var lastFrameMs: Double?
    private var periodMs: Double?
    private var clockOffsetMs: Double?

    static let header = "timestamp_unix_ms,ax_g,ay_g,az_g,gx_rad_s,gy_rad_s,gz_rad_s," +
        "frame_ts_s,frame_subsec,sample_index,samples_in_frame,host_unix_ms\n"

    init(directory: URL) throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd_HH-mm-ss"
        url = directory.appendingPathComponent("whoop_imu_\(f.string(from: Date())).csv")
        FileManager.default.createFile(atPath: url.path, contents: nil)
        handle = try FileHandle(forWritingTo: url)
        handle.write(Self.header.data(using: .utf8)!)
    }

    func record(_ s: WhoopImuSample) {
        let hostMs = Date().timeIntervalSince1970 * 1000
        let frameMs = Double(s.timestampSeconds) * 1000 + Double(s.subSeconds) / 32768.0 * 1000
        if s.sampleIndex == 0 {
            if let last = lastFrameMs, frameMs > last, s.samplesInFrame > 0 {
                let p = (frameMs - last) / Double(s.samplesInFrame)
                if p > 1, p < 1000 { periodMs = periodMs.map { $0 * 0.9 + p * 0.1 } ?? p }
            }
            lastFrameMs = frameMs
        }
        // The band's clock may be wrong (e.g. year 2000): map band time onto the phone clock once.
        if clockOffsetMs == nil { clockOffsetMs = hostMs - frameMs }
        let ts = (lastFrameMs ?? frameMs) + Double(s.sampleIndex) * (periodMs ?? 10) + (clockOffsetMs ?? 0)

        let line = String(format: "%.0f,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f,%u,%u,%d,%d,%.0f\n",
                          ts, s.accelerometerX, s.accelerometerY, s.accelerometerZ,
                          s.gyroscopeX, s.gyroscopeY, s.gyroscopeZ,
                          s.timestampSeconds, UInt32(s.subSeconds), s.sampleIndex, s.samplesInFrame, hostMs)
        buffer.append(line.data(using: .utf8)!)
        total += 1
        windowCount += 1
        lastSampleAt = Date()

        let secs = Date().timeIntervalSince(windowStart)
        if secs >= 2 {
            rate = Double(windowCount) / secs
            windowCount = 0
            windowStart = Date()
        }
        if buffer.count > 32_000 || Date().timeIntervalSince(lastFlush) > 1 { flush() }
    }

    func flush() {
        guard !buffer.isEmpty else { return }
        handle.write(buffer)
        buffer.removeAll(keepingCapacity: true)
        try? handle.synchronize()
        lastFlush = Date()
    }

    func finish() {
        flush()
        try? handle.close()
    }
}

/// Set markers ("I'm starting a set now") written next to the recording.
actor MarkerWriter {
    let url: URL
    init(for recording: URL) {
        url = recording.deletingPathExtension().appendingPathExtension("markers.csv")
        FileManager.default.createFile(atPath: url.path, contents: "timestamp_unix_ms,label\n".data(using: .utf8))
    }
    func add(_ label: String) {
        let line = String(format: "%.0f,%@\n", Date().timeIntervalSince1970 * 1000, label.replacingOccurrences(of: ",", with: " "))
        if let h = try? FileHandle(forWritingTo: url) {
            h.seekToEndOfFile(); h.write(line.data(using: .utf8)!); try? h.close()
        }
    }
}

/// Heart rate + RR intervals (~1/s) from the band's realtime stream, next to the IMU recording.
actor HeartWriter {
    let url: URL
    private let handle: FileHandle?
    private(set) var lastHeartRate: Int = 0
    /// Any heart packet from the band, even one without a reading (no skin contact).
    private(set) var lastPacketAt: Date?
    /// Last packet that carried a real heart-rate value.
    private(set) var lastHeartAt: Date?
    private(set) var readings = 0

    init(for recording: URL) {
        url = recording.deletingPathExtension().appendingPathExtension("heart.csv")
        FileManager.default.createFile(atPath: url.path,
            contents: "timestamp_unix_ms,heart_rate_bpm,rr_interval_ms,band_ts_s\n".data(using: .utf8))
        handle = try? FileHandle(forWritingTo: url)
        handle?.seekToEndOfFile()
    }

    func record(_ s: WhoopRealtimeDataSample) {
        lastPacketAt = Date()
        guard s.heartRate > 0 || s.rrIntervalMs > 0 else { return }
        if s.heartRate > 0 { lastHeartRate = Int(s.heartRate); lastHeartAt = Date() }
        readings += 1
        let line = String(format: "%.0f,%d,%d,%u\n", Date().timeIntervalSince1970 * 1000,
                          Int(s.heartRate), Int(s.rrIntervalMs), s.timestampSeconds)
        handle?.write(line.data(using: .utf8)!)
        if readings % 10 == 0 { try? handle?.synchronize() }
    }

    func finish() { try? handle?.synchronize(); try? handle?.close() }
}
