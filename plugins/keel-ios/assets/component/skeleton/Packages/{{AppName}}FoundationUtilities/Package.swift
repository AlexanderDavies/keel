// swift-tools-version: 6.0
import PackageDescription

// Foundation: clock and identifiers. Depends on nothing.
let package = Package(
    name: "{{AppName}}FoundationUtilities",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FoundationUtilities", targets: ["{{AppName}}FoundationUtilities"]),
    ],
    targets: [
        .target(name: "{{AppName}}FoundationUtilities"),
        .testTarget(
            name: "{{AppName}}FoundationUtilitiesTests",
            dependencies: ["{{AppName}}FoundationUtilities"]
        ),
    ]
)
