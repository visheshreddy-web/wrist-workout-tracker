import Foundation

// LOCAL PATCH (whoop-gym-tracker): raw command + frame tap, used to test history offload.

/// Summary of one frame received from the strap.
public struct WhoopFrameInfo: Sendable {
    public let channel: String          // "data", "command" or "event"
    public let packetType: UInt8
    public let recordType: UInt8
    public let timestampSeconds: UInt32 // band clock
    public let subSeconds: UInt16
    public let payload: Data            // includes the 4-byte CRC trailer
    /// 1 = HISTORY_START, 2 = HISTORY_END, 3 = HISTORY_COMPLETE, nil = not a history marker
    public let historyMarker: Int?
    public let isHistoricalImu: Bool
}

extension WhoopBleClient {
    /// Every frame the strap sends, on any channel.
    public func frames() -> AsyncStream<WhoopFrameInfo> {
        let id = UUID()
        return AsyncStream { [weak self] continuation in
            guard let self else { continuation.finish(); return }
            continuation.onTermination = { [weak self] _ in
                self?.connectionManager.bleQueue.async { [weak self] in
                    self?.frameContinuations.removeValue(forKey: id)
                }
            }
            connectionManager.syncOnBleQueue { self.frameContinuations[id] = continuation }
        }
    }

    /// Sends a raw command (packet type 0x23) with the given argument bytes.
    public func sendRawCommand(_ command: UInt8, arguments: Data) {
        connectionManager.bleQueue.async { [self] in
            connectionManager.writeToStrap(
                WhoopBleFrameParser.buildCommandData(command: command, arguments: arguments))
        }
    }

    func emitFrame(_ frame: WhoopFrame, channel: String) {
        guard !frameContinuations.isEmpty else { return }
        let marker: Int?
        switch frame.metadataMarker {
        case .start: marker = 1
        case .end: marker = 2
        case .complete: marker = 3
        case nil: marker = nil
        }
        let info = WhoopFrameInfo(channel: channel, packetType: frame.packetType, recordType: frame.recordType,
                                  timestampSeconds: frame.dataTimestamp, subSeconds: frame.subSeconds,
                                  payload: frame.payload, historyMarker: marker,
                                  isHistoricalImu: frame.isHistoricalImuPacket)
        for c in frameContinuations.values { c.yield(info) }
    }
}
