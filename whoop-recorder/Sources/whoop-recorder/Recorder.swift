import Foundation
import WhoopBLE

// MARK: - CSV writer + stats (one actor, so samples, ticks and Ctrl+C never race)

actor SessionRecorder {
    let url: URL
    private let handle: FileHandle
    private var buffer = Data()
    private var lastFlush = Date()

    // stats
    private(set) var total = 0
    private var windowCount = 0
    private var windowStart = Date()
    private(set) var lastSampleAt: Date?
    private var printedFirst = false

    // per-sample timestamp reconstruction from the band's frame clock
    private var lastFrameMs: Double?
    private var periodMs: Double?          // estimated time between samples
    private var firstBandMs: Double?
    private var firstHostMs: Double?

    init(directory: URL, suffix: String = "") throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd_HH-mm-ss"
        url = directory.appendingPathComponent("whoop_imu_\(f.string(from: Date()))\(suffix).csv")
        FileManager.default.createFile(atPath: url.path, contents: nil)
        handle = try FileHandle(forWritingTo: url)
        let header = "timestamp_unix_ms,ax_g,ay_g,az_g,gx_rad_s,gy_rad_s,gz_rad_s," +
                     "frame_ts_s,frame_subsec,sample_index,samples_in_frame,host_unix_ms\n"
        handle.write(header.data(using: .utf8)!)
    }

    func record(_ s: WhoopImuSample) {
        let hostMs = Date().timeIntervalSince1970 * 1000
        let frameMs = Double(s.timestampSeconds) * 1000 + Double(s.subSeconds) / 32768.0 * 1000

        // New frame: update the sample-period estimate from the gap between frames.
        if s.sampleIndex == 0 {
            if let last = lastFrameMs, frameMs > last, s.samplesInFrame > 0 {
                let p = (frameMs - last) / Double(s.samplesInFrame)
                if p > 1, p < 1000 { periodMs = periodMs.map { $0 * 0.9 + p * 0.1 } ?? p }
            }
            lastFrameMs = frameMs
        }

        // Use the band clock if it looks sane (within a day of the Mac clock), else the Mac clock.
        let bandOK = abs(frameMs - hostMs) < 86_400_000
        let ts: Double
        if bandOK {
            ts = (lastFrameMs ?? frameMs) + Double(s.sampleIndex) * (periodMs ?? 0)
        } else {
            ts = hostMs
        }
        if firstBandMs == nil, bandOK { firstBandMs = frameMs; firstHostMs = hostMs }

        let line = String(format: "%.0f,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f,%u,%u,%d,%d,%.0f\n",
                          ts, s.accelerometerX, s.accelerometerY, s.accelerometerZ,
                          s.gyroscopeX, s.gyroscopeY, s.gyroscopeZ,
                          s.timestampSeconds, UInt32(s.subSeconds), s.sampleIndex, s.samplesInFrame, hostMs)
        buffer.append(line.data(using: .utf8)!)

        total += 1
        windowCount += 1
        lastSampleAt = Date()

        if !printedFirst {
            printedFirst = true
            log("First IMU sample: accel (\(s.accelerometerX), \(s.accelerometerY), \(s.accelerometerZ)) g, " +
                "gyro (\(s.gyroscopeX), \(s.gyroscopeY), \(s.gyroscopeZ)) rad/s, \(s.samplesInFrame) samples per frame" +
                (bandOK ? "" : "  [band clock looks off; using Mac time]"))
        }

        if buffer.count > 32_000 || Date().timeIntervalSince(lastFlush) > 1 { flush() }
    }

    /// Called every 10 s: prints the measured rate.
    func tick() {
        let secs = Date().timeIntervalSince(windowStart)
        let rate = Double(windowCount) / max(secs, 0.001)
        var msg = String(format: "Rate: %.1f samples/s (Mac clock)", rate)
        if let p = periodMs { msg += String(format: ", %.1f Hz (band clock)", 1000 / p) }
        msg += "  |  total \(total)"
        log(msg)
        windowCount = 0
        windowStart = Date()
        flush()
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
        log("Saved \(total) samples to \(url.path)")
    }
}

func log(_ s: String) {
    let f = DateFormatter()
    f.dateFormat = "HH:mm:ss"
    print("[\(f.string(from: Date()))] \(s)")
    fflush(stdout)
}

// MARK: - Main

@main
struct WhoopRecorderMain {
    static func main() async {
        // Usage: whoop-recorder [--band 1234] [--out recordings]
        var bandFilter = ""
        var historyTest = false
        var imuHistorical = false
        var outPath = FileManager.default.currentDirectoryPath + "/recordings"
        var args = CommandLine.arguments.dropFirst().makeIterator()
        while let a = args.next() {
            switch a {
            case "--band": bandFilter = args.next() ?? bandFilter
            case "--out": outPath = args.next() ?? outPath
            case "--history-test": historyTest = true
            case "--imu-historical": imuHistorical = true; historyTest = true; HistoryProbe.skipReplay = true
            case "--clear-history": historyTest = true; HistoryProbe.acknowledge = true
            default: log("Unknown option \(a). Usage: whoop-recorder [--band 1234] [--out dir] [--history-test] [--clear-history]"); exit(2)
            }
        }
        if bandFilter.isEmpty {
            log("Pass --band with the last digits of your band's Bluetooth name (it advertises as \"W 5C00…\")."); exit(2)
        }
        let outDir = URL(fileURLWithPath: outPath)
        let recorder: SessionRecorder
        do { recorder = try SessionRecorder(directory: outDir) } catch {
            log("Could not create CSV in \(outDir.path): \(error)"); exit(1)
        }
        log("Recording to \(recorder.url.path)")
        let historyRecorder = historyTest ? try? SessionRecorder(directory: outDir, suffix: "_history") : nil

        // Ctrl+C: flush and exit cleanly.
        signal(SIGINT, SIG_IGN)
        let sigint = DispatchSource.makeSignalSource(signal: SIGINT, queue: .main)
        sigint.setEventHandler {
            log("Stopping…")
            Task {
                await recorder.finish()
                await historyRecorder?.finish()
                if historyTest { HistoryProbe.printSummary() }
                exit(0)
            }
        }
        sigint.resume()

        let client = WhoopBleClient()

        // Find the band whose name contains bandFilter. WhoopBLE's own discover() takes whichever
        // band it sees first, so we scan ourselves and hand WhoopBLE the exact one.
        let scanner = BandScanner()
        var device: WhoopDevice?
        for attempt in 1...6 where device == nil {
            log("Scanning for WHOOP band \"\(bandFilter)\" (try \(attempt)/6)…")
            let (match, all) = await scanner.find(nameFilter: bandFilter, seconds: 6)
            if let match {
                // Connect to it ourselves first; WhoopBLE's discover() prefers bands already
                // connected to the Mac, so it then adopts exactly this one.
                log("Found \"\(match.name)\". Connecting to it…")
                guard await scanner.hold(match.id) else { continue }
                let found = await client.discover()
                if let found, found.id == match.id {
                    device = found
                } else {
                    log("WhoopBLE picked \(found?.name ?? "nothing") instead of \"\(match.name)\". Retrying…")
                }
            } else if !all.isEmpty {
                log("Found \(all.map { "\"\($0.name)\"" }.joined(separator: ", ")) but none match \"\(bandFilter)\".")
            }
        }
        guard let device else {
            log("Band \"\(bandFilter)\" not found. Is it charged, close to the Mac, and NOT connected to the WHOOP app on your phone?")
            await recorder.finish(); exit(1)
        }
        log("Selected: \(device.name ?? "unnamed") [\(device.id)]")

        // Subscribe BEFORE starting the stream (samples are not replayed).
        Task {
            for await s in client.imuSamples() {
                if s.isHistorical { await historyRecorder?.record(s) } else { await recorder.record(s) }
            }
        }
        if historyTest { HistoryProbe.watch(client) }

        func connectAndStart() async -> Bool {
            do {
                if client.state != .ready && client.state != .streaming {
                    log("Connecting…")
                    try await client.connect(to: device)
                }
                log("Starting IMU stream…")
                try await client.startImuStreaming()
                log("IMU stream requested. Move your wrist; samples should start now.")
                return true
            } catch {
                log("Connect/start failed: \(error.localizedDescription)")
                return false
            }
        }

        while !(await connectAndStart()) {
            try? await Task.sleep(nanoseconds: 3_000_000_000)
        }
        let startedAt = Date()
        if imuHistorical {
            // Noop: TOGGLE_IMU_MODE_HISTORICAL = 105 (0x69), payload [0x01]. Undocumented behaviour.
            log("[history] Sending TOGGLE_IMU_MODE_HISTORICAL (0x69) [01]")
            client.sendRawCommand(0x69, arguments: Data([0x01]))
            try? await Task.sleep(nanoseconds: 3_000_000_000)
        }
        if historyTest { await HistoryProbe.run(client) }
        var realtimeProbeStarted = false

        // Every 10 s: print the rate; reconnect if data stopped.
        while true {
            try? await Task.sleep(nanoseconds: 10_000_000_000)
            await recorder.tick()

            let last = await recorder.lastSampleAt
            let silentFor = Date().timeIntervalSince(last ?? startedAt)

            // Go/no-go helper: no IMU at all after 20 s → see what else the band sends.
            if last == nil, silentFor > 20, !realtimeProbeStarted {
                realtimeProbeStarted = true
                log("No IMU samples after 20 s. Probing the regular realtime stream to see what does come through…")
                Task {
                    var n = 0
                    for await r in client.realtimeSamples() {
                        n += 1
                        if n <= 5 { log("Realtime sample #\(n): \(String(describing: r))") }
                        if n == 5 { log("(realtime data works; raw IMU does not on this band/firmware)") }
                    }
                }
                do { try await client.startRealtimeStreaming() } catch {
                    log("Realtime stream failed too: \(error.localizedDescription)")
                }
                continue
            }

            if last != nil, silentFor > 30 {
                log("No data for \(Int(silentFor)) s (state: \(client.state)). Reconnecting…")
                _ = await connectAndStart()
            }
        }
    }
}
