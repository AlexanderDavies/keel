// swift-tools-version: 6.0
import PackageDescription

// Data: Home's server status: the ping client, the local store (GRDB through {{AppName}}FoundationStorage) and fakes.
let package = Package(
    name: "{{AppName}}DataHome",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}DataHome", targets: ["{{AppName}}DataHome"]),
    ],
    dependencies: [
        .package(path: "../{{AppName}}FoundationUtilities"),
        .package(path: "../{{AppName}}FoundationDiagnostics"),
        .package(path: "../{{AppName}}FoundationStorage"),
        .package(path: "../{{AppName}}FoundationNetwork"),
    ],
    targets: [
        .target(
            name: "{{AppName}}DataHome",
            dependencies: [
                .product(name: "{{AppName}}FoundationUtilities", package: "{{AppName}}FoundationUtilities"),
                .product(name: "{{AppName}}FoundationDiagnostics", package: "{{AppName}}FoundationDiagnostics"),
                .product(name: "{{AppName}}FoundationStorage", package: "{{AppName}}FoundationStorage"),
                .product(name: "{{AppName}}FoundationNetwork", package: "{{AppName}}FoundationNetwork"),
            ]
        ),
        .testTarget(
            name: "{{AppName}}DataHomeTests",
            dependencies: [
                "{{AppName}}DataHome",
                .product(name: "{{AppName}}FoundationUtilities", package: "{{AppName}}FoundationUtilities"),
                .product(name: "{{AppName}}FoundationStorage", package: "{{AppName}}FoundationStorage"),
                .product(name: "{{AppName}}FoundationNetwork", package: "{{AppName}}FoundationNetwork"),
            ]
        ),
    ]
)
