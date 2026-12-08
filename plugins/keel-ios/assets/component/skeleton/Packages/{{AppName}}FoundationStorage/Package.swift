// swift-tools-version: 6.0
import PackageDescription

// Foundation: the GRDB database and Keychain storage. Depends on GRDB only.
let package = Package(
    name: "{{AppName}}FoundationStorage",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FoundationStorage", targets: ["{{AppName}}FoundationStorage"]),
    ],
    dependencies: [
        .package(url: "https://github.com/groue/GRDB.swift", exact: "7.12.1"),
    ],
    targets: [
        .target(
            name: "{{AppName}}FoundationStorage",
            dependencies: [.product(name: "GRDB", package: "GRDB.swift")]
        ),
        .testTarget(
            name: "{{AppName}}FoundationStorageTests",
            dependencies: ["{{AppName}}FoundationStorage"]
        ),
    ]
)
