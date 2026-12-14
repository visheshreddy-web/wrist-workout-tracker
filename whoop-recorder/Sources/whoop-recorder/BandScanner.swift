import CoreBluetooth
import Foundation

/// Scans for WHOOP bands and returns the one whose Bluetooth name contains `nameFilter`
/// (e.g. "1234"), so the recorder never grabs another band by accident.
final class BandScanner: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate, @unchecked Sendable {
    struct Seen { let id: UUID; let name: String; var rssi: Int }

    // WHOOP service UUIDs (Gen 4, Maverick/5.0, Puffin), same as WhoopBLE uses.
    private static let services = [
        CBUUID(string: "61080001-8d6d-82b8-614a-1c8cb0f8dcc6"),
        CBUUID(string: "fd4b0001-cce1-4033-93ce-002d5875f58a"),
        CBUUID(string: "11500001-6215-11ee-8c99-0242ac120002"),
    ]

    private let queue = DispatchQueue(label: "band-scanner")
    private var central: CBCentralManager!
    private var seen: [UUID: Seen] = [:]
    private var poweredOn: CheckedContinuation<Bool, Never>?

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: queue)
    }

    /// Scans for `seconds`, printing every WHOOP band found. Returns the match, if any.
    func find(nameFilter: String, seconds: Double) async -> (match: Seen?, all: [Seen]) {
        guard await waitForPower() else { return (nil, []) }
        queue.sync {
            seen = [:]
            // Bands already connected to this Mac don't advertise; include them too.
            for p in central.retrieveConnectedPeripherals(withServices: Self.services) {
                seen[p.identifier] = Seen(id: p.identifier, name: p.name ?? "unnamed", rssi: 0)
            }
            central.scanForPeripherals(withServices: Self.services,
                                       options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])
        }
        try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
        let all: [Seen] = queue.sync {
            central.stopScan()
            return Array(seen.values).sorted { $0.name < $1.name }
        }
        let match = all.first { $0.name.localizedCaseInsensitiveContains(nameFilter) }
        return (match, all)
    }

    /// Connects to the chosen band from this scanner and discovers its WHOOP service, so the band
    /// is connected to the Mac. WhoopBLE's discover() then picks up exactly this connected band.
    func hold(_ id: UUID, timeout: Double = 15) async -> Bool {
        await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
            queue.async {
                guard let p = self.central.retrievePeripherals(withIdentifiers: [id]).first else {
                    c.resume(returning: false); return
                }
                self.held = p
                p.delegate = self
                self.holdDone = c
                self.central.connect(p, options: nil)
                self.queue.asyncAfter(deadline: .now() + timeout) {
                    if let done = self.holdDone {
                        self.holdDone = nil
                        log("Timed out connecting to the band.")
                        done.resume(returning: false)
                    }
                }
            }
        }
    }

    private var held: CBPeripheral?
    private var holdDone: CheckedContinuation<Bool, Never>?

    private func finishHold(_ ok: Bool) {
        if let done = holdDone { holdDone = nil; done.resume(returning: ok) }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        guard peripheral == held else { return }
        peripheral.discoverServices(Self.services)
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        log("Could not connect to the band: \(error?.localizedDescription ?? "unknown error")")
        finishHold(false)
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error { log("Service discovery failed: \(error.localizedDescription)") }
        finishHold(error == nil)
    }

    private func waitForPower() async -> Bool {
        if queue.sync(execute: { central.state == .poweredOn }) { return true }
        return await withCheckedContinuation { c in
            queue.async {
                if self.central.state == .poweredOn { c.resume(returning: true) } else { self.poweredOn = c }
            }
        }
    }

    // MARK: CBCentralManagerDelegate (runs on `queue`)

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn:
            poweredOn?.resume(returning: true); poweredOn = nil
        case .unauthorized:
            log("Bluetooth permission denied. Allow it: System Settings → Privacy & Security → Bluetooth → Terminal.")
            poweredOn?.resume(returning: false); poweredOn = nil
        case .poweredOff:
            log("Bluetooth is off. Turn it on in Control Center.")
        default:
            break
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name ?? "unnamed"
        if seen[peripheral.identifier] == nil {
            log("  saw WHOOP band: \"\(name)\" (signal \(RSSI) dBm)")
        }
        seen[peripheral.identifier] = Seen(id: peripheral.identifier, name: name, rssi: RSSI.intValue)
    }
}
