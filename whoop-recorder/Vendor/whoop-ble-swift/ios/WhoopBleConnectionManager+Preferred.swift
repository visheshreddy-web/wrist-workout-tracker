import Foundation

// LOCAL PATCH (whoop-gym-tracker): restrict discovery/auto-reconnect to one specific band.
private var preferredIds: [ObjectIdentifier: UUID] = [:]
private let preferredLock = NSLock()

extension WhoopBleConnectionManager {
    var preferredPeripheralId: UUID? {
        get { preferredLock.lock(); defer { preferredLock.unlock() }; return preferredIds[ObjectIdentifier(self)] }
        set { preferredLock.lock(); preferredIds[ObjectIdentifier(self)] = newValue; preferredLock.unlock() }
    }
}

extension WhoopBleClient {
    /// Only this band will be found, connected or auto-reconnected. nil = any band (library default).
    public func setPreferredDevice(_ id: UUID?) {
        connectionManager.preferredPeripheralId = id
    }
}
