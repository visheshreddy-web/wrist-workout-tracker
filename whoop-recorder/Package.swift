// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "WhoopRecorder",
    platforms: [.macOS(.v13)],
    dependencies: [
        // Local copy of WhoopBLE 0.1.51 with a small diagnostics patch (raw commands + frame tap).
        .package(path: "Vendor/whoop-ble-swift"),
    ],
    targets: [
        .executableTarget(
            name: "whoop-recorder",
            dependencies: [.product(name: "WhoopBLE", package: "whoop-ble-swift")]
        ),
    ]
)
