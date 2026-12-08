// swift-tools-version: 6.0
import PackageDescription

// UI: the design system (tokens and components). Depends on no Data, Feature or Foundation package (only
// {{AppName}}FoundationUtilities may be added). Its tests own the snapshot-testing pin.
let package = Package(
    name: "{{AppName}}UI",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}UI", targets: ["{{AppName}}UI"]),
    ],
    dependencies: [
        .package(url: "https://github.com/pointfreeco/swift-snapshot-testing", exact: "1.19.7"),
    ],
    targets: [
        .target(
            name: "{{AppName}}UI",
            resources: [.process("Resources")]
        ),
        .testTarget(
            name: "{{AppName}}UITests",
            dependencies: [
                "{{AppName}}UI",
                .product(name: "SnapshotTesting", package: "swift-snapshot-testing"),
            ],
            exclude: ["__Snapshots__"]
        ),
    ]
)
