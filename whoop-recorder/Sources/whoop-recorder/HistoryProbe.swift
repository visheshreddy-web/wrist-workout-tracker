import Foundation
import WhoopBLE

/// Read-only test of the band's stored history (Noop PROTOCOL.md section 7):
///   SET_CLOCK (10)            so the band's clock is valid (Noop: no history while the RTC is lost)
///   GET_DATA_RANGE (0x22)     how much is stored
///   SEND_HISTORICAL_DATA (0x16) start the replay
/// It NEVER sends HISTORICAL_DATA_RESULT (0x17): that ack lets the band delete ("trim") the chunk.
/// Without the ack the band should stop after the first chunk and keep everything.
enum HistoryProbe {
    static let setClock: UInt8 = 0x0A
    static let getDataRange: UInt8 = 0x22
    static let sendHistoricalData: UInt8 = 0x16
    static let historicalDataResult: UInt8 = 0x17

    /// When true, every HISTORY_END is acknowledged, which lets the band DELETE that chunk.
    nonisolated(unsafe) static var acknowledge = false
    nonisolated(unsafe) private static var lastToken = Data()
    nonisolated(unsafe) private static var acks = 0
    nonisolated(unsafe) private static var historyBytes = 0
    nonisolated(unsafe) private static var historyRecords = 0
    nonisolated(unsafe) private static var client: WhoopBleClient?

    private static let lock = NSLock()
    nonisolated(unsafe) private static var counts: [String: Int] = [:]
    nonisolated(unsafe) private static var histImuSamples = 0
    nonisolated(unsafe) private static var histFirst: UInt32 = .max
    nonisolated(unsafe) private static var histLast: UInt32 = 0
    nonisolated(unsafe) private static var markers: [String] = []

    static func watch(_ client: WhoopBleClient) {
        Self.client = client
        Task {
            for await f in client.frames() {
                let liveImu = f.packetType == 0x2B && f.recordType == 21
                let key = "\(f.channel) type 0x\(String(f.packetType, radix: 16)) record \(f.recordType)"
                lock.lock()
                counts[key, default: 0] += 1
                let n = counts[key]!
                if [0x2F, 0x30, 0x32, 0x34].contains(f.packetType) {
                    historyRecords += 1; historyBytes += f.payload.count
                }
                if f.isHistoricalImu {
                    histFirst = min(histFirst, f.timestampSeconds); histLast = max(histLast, f.timestampSeconds)
                    histImuSamples += 100
                }
                lock.unlock()
                if liveImu { continue }
                if f.channel == "command" {
                    log("[history] command response: \(hex(f.payload, 48))")
                } else if let m = f.historyMarker {
                    let name = ["", "HISTORY_START", "HISTORY_END", "HISTORY_COMPLETE"][m]
                    lock.lock(); markers.append(name); lock.unlock()
                    log("[history] \(name)  band time \(f.timestampSeconds) (\(date(f.timestampSeconds)))  \(hex(f.payload, 32))")
                    if m == 2 { acknowledgeEnd(f.payload) }
                    if m == 3 {
                        log("[history] HISTORY_COMPLETE: band has sent everything. Checking the range again…")
                        client.sendRawCommand(getDataRange, arguments: Data([0]))
                        try? await Task.sleep(nanoseconds: 2_000_000_000)
                        printSummary()
                    }
                } else if n <= 3 || n % 50 == 0 {
                    log("[history] \(key) #\(n), band time \(f.timestampSeconds) (\(date(f.timestampSeconds))), \(f.payload.count) bytes" +
                        (f.isHistoricalImu ? "  <-- STORED IMU" : ""))
                }
            }
        }
    }

    /// HISTORY_END payload: token = bytes 13..<21 (trim cursor u32 + 4 bytes), echoed back as [1] + token.
    private static func acknowledgeEnd(_ payload: Data) {
        guard acknowledge else { return }
        let p = Data(payload)
        guard p.count == 28 else { log("[history] unexpected HISTORY_END length \(p.count); not acknowledging"); return }
        let token = p.subdata(in: 13..<21)
        let cursor = token.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }.littleEndian
        if token.allSatisfy({ $0 == 0xFF }) || [0xFFFF_FFFF, 0xFEFE_FEFE, 0xFDFD_FDFD].contains(cursor) {
            log("[history] END with special cursor 0x\(String(cursor, radix: 16)): nothing to acknowledge"); return
        }
        lock.lock()
        let dup = token == lastToken
        if !dup { lastToken = token; acks += 1 }
        let n = acks
        lock.unlock()
        if dup { return }
        log("[history] ACK #\(n) cursor 0x\(String(cursor, radix: 16)) (band may now delete this chunk)")
        client?.sendRawCommand(historicalDataResult, arguments: Data([1]) + token)
    }

    /// Only read the data range; don't start a history replay.
    nonisolated(unsafe) static var skipReplay = false

    static func run(_ client: WhoopBleClient) async {
        let now = Date().timeIntervalSince1970
        var clock = Data()
        clock.append(le32(UInt32(now)))
        clock.append(le32(UInt32((now - floor(now)) * 32768)))
        log("[history] SET_CLOCK to now (\(Int(now)))")
        client.sendRawCommand(setClock, arguments: clock)
        try? await Task.sleep(nanoseconds: 2_000_000_000)
        log("[history] GET_DATA_RANGE")
        client.sendRawCommand(getDataRange, arguments: Data([0]))
        try? await Task.sleep(nanoseconds: 2_000_000_000)
        if skipReplay { return }
        log("[history] SEND_HISTORICAL_DATA (read-only: no acknowledgements will be sent)")
        client.sendRawCommand(sendHistoricalData, arguments: Data([0]))
    }

    static func printSummary() {
        lock.lock(); defer { lock.unlock() }
        log("[history] ===== summary =====")
        for (k, v) in counts.sorted(by: { $0.key < $1.key }) { log("[history]   \(k): \(v) frames") }
        log("[history]   markers: \(markers.count) (\(markers.filter { $0 == "HISTORY_END" }.count) chunk ends), acknowledgements sent: \(acks)")
        log("[history]   history received: \(historyRecords) records, \(historyBytes) bytes")
        if histImuSamples > 0 {
            log("[history]   stored IMU: ~\(histImuSamples) samples, band time \(histFirst)–\(histLast) " +
                "(\(date(histFirst)) to \(date(histLast)))")
        } else {
            log("[history]   stored IMU: none received")
        }
    }

    private static func le32(_ v: UInt32) -> Data { withUnsafeBytes(of: v.littleEndian) { Data($0) } }
    private static func hex(_ d: Data, _ n: Int) -> String {
        d.prefix(n).map { String(format: "%02x", $0) }.joined(separator: " ") + (d.count > n ? " …" : "")
    }
    private static func date(_ s: UInt32) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f.string(from: Date(timeIntervalSince1970: TimeInterval(s)))
    }
}
