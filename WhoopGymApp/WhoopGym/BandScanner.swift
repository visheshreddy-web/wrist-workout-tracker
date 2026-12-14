import CoreBluetooth
import Foundation

/// Finds WHOOP bands by their ADVERTISED name (e.g. "W 5C00XXXXXX") and returns the one matching
/// the filter. Connected bands report a different name (the owner's), so matching must use adverts.
final class BandScanner: NSObject, CBCentralManagerDelegate, @unchecked Sendable {
    struct Seen: Sendable { let id: UUID; let name: String; let rssi: Int }

    private static let services = [
        CBUUID(string: "61080001-8d6d-82b8-614a-1c8cb0f8dcc6"), // Gen 4
        CBUUID(string: "fd4b0001-cce1-4033-93ce-002d5875f58a"), // 5.0 / MG
        CBUUID(string: "11500001-6215-11ee-8c99-0242ac120002"), // Puffin
    ]

    private let queue = DispatchQueue(label: "band-scanner")
    private var central: CBCentralManager!
    private var seen: [UUID: Seen] = [:]
    private var powerWaiters: [CheckedContinuation<Bool, Never>] = []

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: queue, options: [CBCentralManagerOptionShowPowerAlertKey: true])
    }

    func find(nameFilter: String, seconds: Double) async -> (match: Seen?, all: [Seen], error: String?) {
        let state = await waitForPower()
        if let state { return (nil, [], state) }
        queue.sync {
            seen = [:]
            central.scanForPeripherals(withServices: Self.services, options: nil)
        }
        let deadline = Date().addingTimeInterval(seconds)
        while Date() < deadline {
            try? await Task.sleep(nanoseconds: 250_000_000)
            let hit = queue.sync { seen.values.first { $0.name.localizedCaseInsensitiveContains(nameFilter) } }
            if hit != nil { break }
        }
        let all: [Seen] = queue.sync { central.stopScan(); return Array(seen.values) }
        return (all.first { $0.name.localizedCaseInsensitiveContains(nameFilter) }, all, nil)
    }

    /// nil when powered on, else a message for the user.
    private func waitForPower() async -> String? {
        for _ in 0..<20 {
            let s = queue.sync { central.state }
            switch s {
            case .poweredOn: return nil
            case .unauthorized: return "Bluetooth permission denied: Settings → Privacy → Bluetooth → Whoop Gym."
            case .poweredOff: return "Bluetooth is off."
            case .unsupported: return "Bluetooth LE not supported."
            default: try? await Task.sleep(nanoseconds: 250_000_000)
            }
        }
        return "Bluetooth not ready."
    }

    func centralManagerDidUpdateState(_ central: CBCentralManager) {}

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name ?? "unnamed"
        seen[peripheral.identifier] = Seen(id: peripheral.identifier, name: name, rssi: RSSI.intValue)
    }
}
